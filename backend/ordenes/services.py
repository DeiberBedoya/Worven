from django.db import transaction
from rest_framework.exceptions import ValidationError

from carrito.models import Carrito
from productos.models import VarianteProducto
from .models import ItemOrden, Orden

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
            # El stock ya se habia descontado al aprobarse el pago: se repone.
            for item in orden.items.all():
                variante = VarianteProducto.objects.select_for_update().filter(sku=item.sku).first()
                if variante:
                    variante.stock += item.cantidad
                    variante.save(update_fields=['stock'])
        orden.estado = Orden.Estado.CANCELADO
        orden.save(update_fields=['estado'])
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

        orden.estado = nuevo_estado
        orden.save(update_fields=['estado', 'codigo_rastreo'])
    return orden
