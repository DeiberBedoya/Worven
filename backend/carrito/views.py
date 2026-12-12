from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from productos.models import VarianteProducto
from .models import Carrito, ItemCarrito
from .serializers import (
    AgregarItemSerializer,
    CarritoSerializer,
    ItemCarritoResumenSerializer,
    ModificarItemSerializer,
    validar_stock,
)


def obtener_carrito(usuario) -> Carrito:
    # get_or_create cubre usuarios creados antes de existir el módulo.
    carrito, _ = Carrito.objects.get_or_create(usuario=usuario)
    return carrito


def datos_carrito(carrito: Carrito) -> dict:
    items = list(
        carrito.items.select_related('variante__producto').order_by('id')
    )
    return {
        'id': carrito.id,
        'cantidad_items': sum(i.cantidad for i in items),
        'items': items,
        'total': sum((i.subtotal for i in items), start=0),
    }


class CarritoMeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=CarritoSerializer)
    def get(self, request):
        carrito = obtener_carrito(request.user)
        return Response(CarritoSerializer(datos_carrito(carrito)).data)


class CarritoItemsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=AgregarItemSerializer, responses=ItemCarritoResumenSerializer)
    def post(self, request):
        entrada = AgregarItemSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        id_variante = entrada.validated_data['id_variante']
        cantidad = entrada.validated_data['cantidad']

        carrito = obtener_carrito(request.user)
        with transaction.atomic():
            try:
                variante = (
                    VarianteProducto.objects.select_for_update()
                    .select_related('producto')
                    .get(pk=id_variante, producto__activo=True)
                )
            except VarianteProducto.DoesNotExist:
                raise ValidationError({'id_variante': 'La variante no existe o no está disponible.'})

            item = ItemCarrito.objects.filter(carrito=carrito, variante=variante).first()
            cantidad_final = cantidad + (item.cantidad if item else 0)
            validar_stock(variante, cantidad_final)

            if item:
                item.cantidad = cantidad_final
                item.save(update_fields=['cantidad'])
                codigo = status.HTTP_200_OK
            else:
                item = ItemCarrito.objects.create(carrito=carrito, variante=variante, cantidad=cantidad)
                codigo = status.HTTP_201_CREATED

        return Response(ItemCarritoResumenSerializer(item).data, status=codigo)

    @extend_schema(operation_id='carritos_items_vaciar', responses={204: None})
    def delete(self, request):
        carrito = obtener_carrito(request.user)
        carrito.items.all().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CarritoItemDetalleView(APIView):
    permission_classes = [IsAuthenticated]

    def _item_propio(self, request, pk):
        # Solo items del carrito del usuario autenticado: los ajenos responden 404.
        carrito = obtener_carrito(request.user)
        try:
            return ItemCarrito.objects.select_related('variante__producto').get(pk=pk, carrito=carrito)
        except ItemCarrito.DoesNotExist:
            raise NotFound('El item no existe en tu carrito.')

    @extend_schema(request=ModificarItemSerializer, responses=ItemCarritoResumenSerializer)
    def patch(self, request, pk):
        entrada = ModificarItemSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        with transaction.atomic():
            item = self._item_propio(request, pk)
            variante = VarianteProducto.objects.select_for_update().get(pk=item.variante_id)
            validar_stock(variante, entrada.validated_data['cantidad'])
            item.cantidad = entrada.validated_data['cantidad']
            item.save(update_fields=['cantidad'])
        return Response(ItemCarritoResumenSerializer(item).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        self._item_propio(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
