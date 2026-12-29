from rest_framework import serializers

from productos.models import VarianteProducto
from .models import ItemCarrito


class ItemCarritoSerializer(serializers.ModelSerializer):
    id_item_carrito = serializers.IntegerField(source='id', read_only=True)
    id_variante = serializers.IntegerField(source='variante_id', read_only=True)
    nombre = serializers.CharField(source='variante.producto.nombre', read_only=True)
    talla = serializers.CharField(source='variante.talla', read_only=True)
    color = serializers.CharField(source='variante.color', read_only=True)
    precio = serializers.DecimalField(
        source='variante.producto.precio', max_digits=10, decimal_places=2, read_only=True,
    )
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    stock = serializers.IntegerField(source='variante.stock', read_only=True)

    class Meta:
        model = ItemCarrito
        fields = ['id_item_carrito', 'id_variante', 'nombre', 'talla', 'color', 'precio', 'cantidad', 'subtotal',
                  'stock']


class ItemCarritoResumenSerializer(serializers.ModelSerializer):
    """Respuesta corta de agregar/modificar un item."""
    id_item_carrito = serializers.IntegerField(source='id', read_only=True)
    id_variante = serializers.IntegerField(source='variante_id', read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = ItemCarrito
        fields = ['id_item_carrito', 'id_variante', 'cantidad', 'subtotal']


class CarritoSerializer(serializers.Serializer):
    id_carrito = serializers.IntegerField(source='id')
    cantidad_items = serializers.IntegerField()
    items = ItemCarritoSerializer(many=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2)


class AgregarItemSerializer(serializers.Serializer):
    id_variante = serializers.IntegerField()
    cantidad = serializers.IntegerField(min_value=1)


class ModificarItemSerializer(serializers.Serializer):
    cantidad = serializers.IntegerField(min_value=1)


def validar_stock(variante: VarianteProducto, cantidad: int) -> None:
    """Lanza error de validación si se pide más de lo que hay en esa talla y color."""
    if cantidad > variante.stock:
        if variante.stock == 0:
            mensaje = 'Esta variante está agotada.'
        else:
            mensaje = f'Solo hay {variante.stock} unidades disponibles de esta variante.'
        raise serializers.ValidationError({'cantidad': mensaje})
