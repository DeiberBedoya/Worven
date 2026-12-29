from rest_framework import serializers

from .models import ItemOrden, Orden


class ItemOrdenSerializer(serializers.ModelSerializer):
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = ItemOrden
        fields = ['nombre_producto', 'sku', 'talla', 'color', 'precio_unitario', 'cantidad', 'subtotal']


class CrearOrdenSerializer(serializers.Serializer):
    direccion_envio = serializers.CharField(max_length=200)
    ciudad_envio = serializers.CharField(max_length=100)
    telefono_envio = serializers.CharField(max_length=20)


class OrdenResumenSerializer(serializers.ModelSerializer):
    id_orden = serializers.IntegerField(source='id', read_only=True)

    class Meta:
        model = Orden
        fields = ['id_orden', 'estado', 'estado_pago', 'total', 'fecha']


class OrdenDetalleSerializer(serializers.ModelSerializer):
    id_orden = serializers.IntegerField(source='id', read_only=True)
    items = ItemOrdenSerializer(many=True, read_only=True)

    class Meta:
        model = Orden
        fields = ['id_orden', 'direccion_envio', 'ciudad_envio', 'telefono_envio', 'estado',
                  'estado_pago', 'codigo_rastreo', 'total', 'fecha', 'fecha_envio', 'fecha_entrega',
                  'fecha_cancelacion', 'items']


class CambiarEstadoSerializer(serializers.Serializer):
    estado = serializers.CharField()
    codigo_rastreo = serializers.CharField(max_length=100, required=False, allow_blank=True)


class ConfirmarPagoSerializer(serializers.Serializer):
    id_transaccion = serializers.RegexField(r'^[A-Za-z0-9\-]{1,100}$')
