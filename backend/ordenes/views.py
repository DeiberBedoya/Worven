import logging

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import EsAdmin
from . import pago_demo, wompi
from .models import Orden
from .serializers import (
    CambiarEstadoSerializer,
    ConfirmarPagoSerializer,
    CrearOrdenSerializer,
    OrdenDetalleSerializer,
    OrdenResumenSerializer,
)
from .services import (
    aplicar_resultado_pago,
    cambiar_estado_envio,
    cancelar_orden,
    crear_orden_desde_carrito,
    id_orden_de_referencia,
    iniciar_pago,
)

logger = logging.getLogger(__name__)

def _pagos_no_disponibles():
    return Response(
        {'detail': 'Los pagos no están disponibles en este momento. Intenta más tarde.'},
        status=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


def _es_admin(usuario) -> bool:
    return getattr(usuario, 'rol', None) == 'admin'


class OrdenListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OrdenResumenSerializer(many=True))
    def get(self, request):
        ordenes = Orden.objects.all() if _es_admin(request.user) else Orden.objects.filter(usuario=request.user)
        return Response(OrdenResumenSerializer(ordenes, many=True).data)

    @extend_schema(request=CrearOrdenSerializer, responses=OrdenDetalleSerializer)
    def post(self, request):
        entrada = CrearOrdenSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        orden = crear_orden_desde_carrito(request.user, **entrada.validated_data)
        return Response(OrdenDetalleSerializer(orden).data, status=status.HTTP_201_CREATED)


class OrdenDetalleView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OrdenDetalleSerializer)
    def get(self, request, pk):
        filtro = {} if _es_admin(request.user) else {'usuario': request.user}
        # Las ordenes ajenas responden 404 para no revelar que existen.
        orden = get_object_or_404(Orden.objects.prefetch_related('items'), pk=pk, **filtro)
        return Response(OrdenDetalleSerializer(orden).data)


class OrdenCancelarView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=OrdenResumenSerializer)
    def patch(self, request, pk):
        orden = get_object_or_404(Orden, pk=pk, usuario=request.user)
        orden = cancelar_orden(orden)
        return Response({'id_orden': orden.pk, 'estado': orden.estado})


class OrdenEstadoView(APIView):
    permission_classes = [EsAdmin]

    @extend_schema(request=CambiarEstadoSerializer, responses=OrdenDetalleSerializer)
    def patch(self, request, pk):
        entrada = CambiarEstadoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        orden = get_object_or_404(Orden, pk=pk)
        orden = cambiar_estado_envio(
            orden, entrada.validated_data['estado'], entrada.validated_data.get('codigo_rastreo', ''),
        )
        return Response({'id_orden': orden.pk, 'estado': orden.estado, 'codigo_rastreo': orden.codigo_rastreo})


# ---------------------------------------------------------------------------
# Pagos con Wompi
# ---------------------------------------------------------------------------

class OrdenPagarView(APIView):
    """Inicia el pago: devuelve la URL del checkout de Wompi a la que el frontend redirige."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=None,
        responses=inline_serializer('IniciarPagoRespuesta', {
            'id_orden': serializers.IntegerField(),
            'referencia_pago': serializers.CharField(),
            'url_checkout': serializers.URLField(),
        }),
    )
    def post(self, request, pk):
        orden = get_object_or_404(Orden, pk=pk, usuario=request.user)
        try:
            return Response(iniciar_pago(orden))
        except wompi.WompiNoConfigurado as exc:
            logger.error('Wompi sin configurar: %s', exc)
            return _pagos_no_disponibles()


class ModoPagoView(APIView):
    """Le dice al frontend si los pagos son de demostración, para avisarlo antes de pagar."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(responses=inline_serializer('ModoPagoRespuesta', {'demo': serializers.BooleanField()}))
    def get(self, request):
        return Response({'demo': pago_demo.activo()})


class ConfirmarPagoView(APIView):
    """La página de resultado envía el `id` que Wompi agrega al redirect.

    El backend consulta la transacción directamente a Wompi (no confía en lo que
    diga el navegador) y la aplica a la orden. Sirve también en desarrollo local,
    donde el webhook de Wompi no puede llegar a localhost.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(request=ConfirmarPagoSerializer, responses=OrdenDetalleSerializer)
    def post(self, request):
        entrada = ConfirmarPagoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            transaccion = wompi.consultar_transaccion(entrada.validated_data['id_transaccion'])
        except wompi.WompiNoConfigurado as exc:
            logger.error('Wompi sin configurar: %s', exc)
            return _pagos_no_disponibles()
        except wompi.WompiNoDisponible:
            return Response(
                {'detail': 'No pudimos confirmar el pago con Wompi. Intenta de nuevo en unos segundos.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        id_orden = id_orden_de_referencia((transaccion or {}).get('reference'))
        # Solo se aceptan transacciones de órdenes del propio usuario.
        orden = Orden.objects.filter(pk=id_orden, usuario=request.user).first() if id_orden else None
        if orden is None:
            return Response({'detail': 'No encontramos un pago tuyo con ese identificador.'},
                            status=status.HTTP_404_NOT_FOUND)

        orden = aplicar_resultado_pago(transaccion)
        orden = Orden.objects.prefetch_related('items').get(pk=orden.pk)
        return Response(OrdenDetalleSerializer(orden).data)


class WebhookWompiView(APIView):
    """Wompi avisa aquí el resultado de cada transacción.

    Se valida por firma (checksum), no por JWT. Wompi solo considera entregado el
    evento si respondemos 200; con cualquier otro código lo reintenta.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={200: None})
    def post(self, request):
        evento = request.data if isinstance(request.data, dict) else {}
        try:
            valido = wompi.evento_es_valido(evento)
        except wompi.WompiNoConfigurado as exc:
            logger.error('Webhook de Wompi recibido sin configurar: %s', exc)
            return Response(status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not valido:
            logger.warning('Webhook de Wompi con firma inválida.')
            return Response({'detail': 'Firma inválida.'}, status=status.HTTP_400_BAD_REQUEST)

        if evento.get('event') == 'transaction.updated':
            id_tx = str(((evento.get('data') or {}).get('transaction') or {}).get('id') or '')
            # La firma de Wompi no cubre la referencia ni la moneda: alguien con un evento real
            # podría cambiarlas y aplicarlo a otra orden. Por eso solo se toma el id del evento
            # y la transacción se consulta directamente a Wompi con la llave privada.
            try:
                transaccion = wompi.consultar_transaccion(id_tx) if id_tx else None
            except wompi.WompiNoConfigurado as exc:
                logger.error('Webhook de Wompi recibido sin llave privada: %s', exc)
                return Response(status=status.HTTP_503_SERVICE_UNAVAILABLE)
            except wompi.WompiNoDisponible:
                # Con un código distinto de 200 Wompi reintenta el aviso más tarde.
                logger.warning('Webhook de Wompi: no se pudo consultar la transacción %s.', id_tx)
                return Response(status=status.HTTP_503_SERVICE_UNAVAILABLE)
            if transaccion is None:
                logger.warning('Webhook de Wompi: la transacción %r no existe en Wompi.', id_tx)
            else:
                aplicar_resultado_pago(transaccion)
        return Response(status=status.HTTP_200_OK)
