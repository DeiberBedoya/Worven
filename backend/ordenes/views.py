from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import EsAdmin
from .models import Orden
from .serializers import (
    CambiarEstadoSerializer,
    CrearOrdenSerializer,
    OrdenDetalleSerializer,
    OrdenResumenSerializer,
)
from .services import cambiar_estado_envio, cancelar_orden, crear_orden_desde_carrito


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
