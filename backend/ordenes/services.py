import logging
import re
import secrets

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from carrito.models import Carrito, ItemCarrito
from productos.models import VarianteProducto
from . import wompi
from .models import ItemOrden, Orden

logger = logging.getLogger(__name__)

# Orden permitido del envio: solo se avanza, un paso a la vez.
FLUJO_ENVIO = [Orden.Estado.PENDIENTE, Orden.Estado.ENVIADO, Orden.Estado.ENTREGADO]


def crear_orden_desde_carrito(usuario, direccion_envio, ciudad_envio, telefono_envio) -> Orden:
    """Convierte el carrito actual en una orden (sin pagar) con los datos del producto congelados.

    No descuenta stock (eso ocurre cuando el pago queda aprobado) ni vacia el carrito:
    si el pago falla, el cliente conserva sus productos.
    """
    carrito, _ = Carrito.objects.get_or_create(usuario=usuario)
    with transaction.atomic():
        items = list(carrito.items.select_related('variante__producto').order_by('id'))
        if not items:
            raise ValidationError({'detail': 'Tu carrito está vacío.'})

        # Bloquea las variantes para revisar el stock sin carreras con otras compras.
        variantes = {
            v.pk: v for v in VarianteProducto.objects.select_for_update()
            .select_related('producto').filter(pk__in=[i.variante_id for i in items])
        }
        problemas = []
        for item in items:
            variante = variantes[item.variante_id]
            nombre = f'{variante.producto.nombre} ({variante.talla}/{variante.color})'
            if not variante.producto.activo:
                problemas.append(f'{nombre} ya no está disponible.')
            elif item.cantidad > variante.stock:
                problemas.append(
                    f'{nombre}: pediste {item.cantidad} y solo hay {variante.stock}.'
                    if variante.stock else f'{nombre} está agotado.'
                )
        if problemas:
            raise ValidationError({'detail': 'Revisa tu carrito antes de continuar.', 'items': problemas})

        total = sum((i.subtotal for i in items), start=0)
        orden = Orden.objects.create(
            usuario=usuario,
            direccion_envio=direccion_envio,
            ciudad_envio=ciudad_envio,
            telefono_envio=telefono_envio,
            total=total,
        )
        ItemOrden.objects.bulk_create([
            ItemOrden(
                orden=orden,
                nombre_producto=i.variante.producto.nombre,
                sku=i.variante.sku,
                talla=i.variante.talla,
                color=i.variante.color,
                precio_unitario=i.variante.producto.precio,
                cantidad=i.cantidad,
            ) for i in items
        ])
    return orden


def cancelar_orden(orden: Orden) -> Orden:
    """Cancela una orden que aun no fue despachada. Si ya estaba pagada, devuelve el stock."""
    with transaction.atomic():
        orden = Orden.objects.select_for_update().get(pk=orden.pk)
        if orden.estado != Orden.Estado.PENDIENTE:
            raise ValidationError({'detail': f'No se puede cancelar una orden en estado {orden.estado}.'})
        if orden.estado_pago == Orden.EstadoPago.APROBADO:
            # Se repone solo lo que de verdad se descontó al aprobarse el pago: si hubo
            # sobreventa se restó menos que lo pedido, y reponer `cantidad` inflaría el stock.
            for item in orden.items.all():
                if not item.unidades_descontadas:
                    continue
                variante = VarianteProducto.objects.select_for_update().filter(sku=item.sku).first()
                if variante:
                    variante.stock += item.unidades_descontadas
                    variante.save(update_fields=['stock'])
                item.unidades_descontadas = 0
                item.save(update_fields=['unidades_descontadas'])
        orden.estado = Orden.Estado.CANCELADO
        orden.fecha_cancelacion = timezone.now()
        orden.save(update_fields=['estado', 'fecha_cancelacion'])
    return orden


def cambiar_estado_envio(orden: Orden, nuevo_estado: str, codigo_rastreo: str = '') -> Orden:
    """Avanza el envio (Pendiente -> Enviado -> Entregado). Nunca retrocede ni salta pasos."""
    with transaction.atomic():
        orden = Orden.objects.select_for_update().get(pk=orden.pk)
        if orden.estado == Orden.Estado.CANCELADO:
            raise ValidationError({'estado': 'Una orden cancelada no puede cambiar de estado.'})
        if nuevo_estado not in FLUJO_ENVIO:
            raise ValidationError({'estado': 'Estado inválido. Usa Enviado o Entregado.'})

        actual = FLUJO_ENVIO.index(Orden.Estado(orden.estado))
        nuevo = FLUJO_ENVIO.index(Orden.Estado(nuevo_estado))
        if nuevo <= actual:
            raise ValidationError({'estado': f'No se puede pasar de {orden.estado} a {nuevo_estado}.'})
        if nuevo != actual + 1:
            raise ValidationError({'estado': f'Antes de {nuevo_estado} la orden debe pasar por {FLUJO_ENVIO[actual + 1]}.'})

        if nuevo_estado == Orden.Estado.ENVIADO:
            if orden.estado_pago != Orden.EstadoPago.APROBADO:
                raise ValidationError({'estado': 'No se puede enviar una orden cuyo pago no está aprobado.'})
            codigo_rastreo = (codigo_rastreo or '').strip()
            if not codigo_rastreo:
                raise ValidationError({'codigo_rastreo': 'Ingresa el código de rastreo para marcar como Enviado.'})
            orden.codigo_rastreo = codigo_rastreo
            orden.fecha_envio = timezone.now()
        else:
            orden.fecha_entrega = timezone.now()

        orden.estado = nuevo_estado
        orden.save(update_fields=['estado', 'codigo_rastreo', 'fecha_envio', 'fecha_entrega'])
    return orden


# ---------------------------------------------------------------------------
# Pagos con Wompi
# ---------------------------------------------------------------------------

# Estados finales de una transacción en Wompi que significan "no se pagó".
ESTADOS_WOMPI_RECHAZO = {'DECLINED', 'VOIDED', 'ERROR'}

# Formato de las referencias que generamos: WRV-<id de la orden>-<8 hex>.
PATRON_REFERENCIA = re.compile(r'^WRV-(\d+)-[0-9A-F]{8}$')


def id_orden_de_referencia(referencia: str):
    """Devuelve el id de la orden a la que pertenece una referencia nuestra, o None.

    Se acepta cualquier intento de la orden, no solo el último: si el cliente
    reintentó el pago mientras uno anterior seguía en proceso (p. ej. PSE) y ese
    anterior se aprueba, el cobro ya ocurrió y hay que registrarlo. Una referencia
    no se puede inventar: Wompi exige la firma de integridad, que solo genera el backend.
    """
    coincidencia = PATRON_REFERENCIA.match(referencia or '')
    return int(coincidencia.group(1)) if coincidencia else None


def _verificar_stock_de_la_orden(orden: Orden, variantes_por_sku: dict) -> list:
    """Devuelve la lista de problemas de stock/disponibilidad (vacía si todo está bien)."""
    problemas = []
    for item in orden.items.all():
        variante = variantes_por_sku.get(item.sku)
        nombre = f'{item.nombre_producto} ({item.talla}/{item.color})'
        if variante is None or not variante.producto.activo:
            problemas.append(f'{nombre} ya no está disponible.')
        elif item.cantidad > variante.stock:
            problemas.append(
                f'{nombre}: pediste {item.cantidad} y solo hay {variante.stock}.'
                if variante.stock else f'{nombre} está agotado.'
            )
    return problemas


def _variantes_bloqueadas(orden: Orden) -> dict:
    skus = list(orden.items.values_list('sku', flat=True))
    return {
        v.sku: v for v in VarianteProducto.objects.select_for_update()
        .select_related('producto').filter(sku__in=skus)
    }


def iniciar_pago(orden: Orden) -> dict:
    """Prepara un intento de pago en Wompi y devuelve {referencia_pago, url_checkout}.

    Cada intento usa una referencia nueva (Wompi exige referencias únicas), así
    un cliente puede reintentar después de un pago rechazado.
    """
    with transaction.atomic():
        orden = Orden.objects.select_for_update().get(pk=orden.pk)
        if orden.estado != Orden.Estado.PENDIENTE:
            raise ValidationError({'detail': f'No se puede pagar una orden en estado {orden.estado}.'})
        if orden.estado_pago == Orden.EstadoPago.APROBADO:
            raise ValidationError({'detail': 'Esta orden ya fue pagada.'})

        # El stock pudo cambiar desde que se creó la orden: se revisa antes de cobrar.
        problemas = _verificar_stock_de_la_orden(orden, _variantes_bloqueadas(orden))
        if problemas:
            raise ValidationError({'detail': 'Algunos productos ya no están disponibles.', 'items': problemas})

        referencia = f'WRV-{orden.pk}-{secrets.token_hex(4).upper()}'
        monto = wompi.monto_en_centavos(orden.total)
        url = wompi.url_checkout(referencia, monto, correo_cliente=orden.usuario.correo)

        orden.referencia_pago = referencia
        orden.estado_pago = Orden.EstadoPago.PENDIENTE
        orden.save(update_fields=['referencia_pago', 'estado_pago'])
    return {'id_orden': orden.pk, 'referencia_pago': referencia, 'url_checkout': url}


def aplicar_resultado_pago(transaccion: dict):
    """Aplica a la orden el resultado de una transacción de Wompi.

    Lo usan el webhook y la confirmación desde la página de resultado, así que es
    idempotente: procesar dos veces la misma transacción no descuenta stock dos veces.
    Devuelve la orden actualizada, o None si la transacción no corresponde a ninguna.
    """
    referencia = transaccion.get('reference') or ''
    estado_wompi = transaccion.get('status')
    id_orden = id_orden_de_referencia(referencia)

    with transaction.atomic():
        orden = Orden.objects.select_for_update().filter(pk=id_orden).first() if id_orden else None
        if orden is None:
            logger.warning('Wompi: transacción %s con referencia desconocida %r', transaccion.get('id'), referencia)
            return None

        # Una transacción pertenece a una sola orden: si ya quedó registrada en otra,
        # alguien está reusando un aviso (p. ej. cambiando la referencia de un evento real).
        id_tx = str(transaccion.get('id') or '')
        if id_tx and Orden.objects.filter(id_transaccion=id_tx).exclude(pk=orden.pk).exists():
            logger.error('Wompi: la transacción %s ya está registrada en otra orden; se ignora para la orden %s.',
                         id_tx, orden.pk)
            return orden

        if orden.estado_pago == Orden.EstadoPago.APROBADO:
            id_tx = str(transaccion.get('id', ''))
            if estado_wompi == 'APPROVED' and id_tx != orden.id_transaccion:
                logger.error(
                    'Wompi: segundo pago aprobado (%s) para la orden %s ya pagada con %s. Requiere reembolso.',
                    id_tx, orden.pk, orden.id_transaccion,
                )
            return orden  # ya procesada

        if estado_wompi == 'APPROVED':
            esperado = wompi.monto_en_centavos(orden.total)
            if transaccion.get('amount_in_cents') != esperado or transaccion.get('currency') != wompi.MONEDA:
                logger.error(
                    'Wompi: monto/moneda no coinciden en orden %s (%s %s, esperado %s COP)',
                    orden.pk, transaccion.get('amount_in_cents'), transaccion.get('currency'), esperado,
                )
                return orden

            orden.estado_pago = Orden.EstadoPago.APROBADO
            orden.referencia_pago = referencia
            orden.id_transaccion = str(transaccion.get('id', ''))
            orden.metodo_pago = transaccion.get('payment_method_type') or ''
            orden.fecha_pago = timezone.now()
            orden.save(update_fields=['estado_pago', 'referencia_pago', 'id_transaccion', 'metodo_pago', 'fecha_pago'])

            if orden.estado == Orden.Estado.CANCELADO:
                # Pagó una orden que canceló mientras estaba en Wompi: no se toca el
                # stock y el admin debe gestionar el reembolso.
                logger.error('Wompi: pago aprobado para la orden cancelada %s. Requiere reembolso.', orden.pk)
                return orden

            _descontar_stock_y_limpiar_carrito(orden)

        elif estado_wompi in ESTADOS_WOMPI_RECHAZO:
            if referencia != orden.referencia_pago:
                # Rechazo de un intento viejo: el cliente ya inició otro, no se pisa.
                return orden
            orden.estado_pago = Orden.EstadoPago.RECHAZADO
            orden.id_transaccion = str(transaccion.get('id', ''))
            orden.metodo_pago = transaccion.get('payment_method_type') or ''
            orden.fecha_pago = timezone.now()
            orden.save(update_fields=['estado_pago', 'id_transaccion', 'metodo_pago', 'fecha_pago'])
        # PENDING u otro estado: no cambia nada, llegará otro evento.

    return orden


def _descontar_stock_y_limpiar_carrito(orden: Orden):
    variantes = _variantes_bloqueadas(orden)
    for item in orden.items.all():
        variante = variantes.get(item.sku)
        if variante is None:
            logger.error('Wompi: la variante %s de la orden %s ya no existe.', item.sku, orden.pk)
            continue
        if item.cantidad > variante.stock:
            # Se agotó entre el inicio del pago y la confirmación: el cobro ya se
            # hizo, así que se deja en 0 y se avisa para que el admin lo resuelva.
            logger.error(
                'Wompi: sobreventa en orden %s, %s pidió %s y había %s.',
                orden.pk, item.sku, item.cantidad, variante.stock,
            )
        descontadas = min(item.cantidad, variante.stock)
        variante.stock -= descontadas
        variante.save(update_fields=['stock'])
        item.unidades_descontadas = descontadas
        item.save(update_fields=['unidades_descontadas'])

    # Solo se quitan del carrito los productos que se compraron: si el cliente
    # agregó otras cosas mientras pagaba, se conservan.
    ItemCarrito.objects.filter(
        carrito__usuario=orden.usuario, variante__sku__in=list(variantes),
    ).delete()
