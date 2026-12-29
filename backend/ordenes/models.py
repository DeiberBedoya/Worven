from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Orden(models.Model):
    class Estado(models.TextChoices):
        # Solo del envio. El pago tiene su propio ciclo (estado_pago).
        PENDIENTE = 'Pendiente', 'Pendiente'
        ENVIADO = 'Enviado', 'Enviado'
        ENTREGADO = 'Entregado', 'Entregado'
        CANCELADO = 'Cancelado', 'Cancelado'

    class EstadoPago(models.TextChoices):
        PENDIENTE = 'Pendiente', 'Pendiente'
        APROBADO = 'Aprobado', 'Aprobado'
        RECHAZADO = 'Rechazado', 'Rechazado'

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='ordenes', on_delete=models.PROTECT)
    direccion_envio = models.CharField(max_length=200)
    ciudad_envio = models.CharField(max_length=100)
    telefono_envio = models.CharField(max_length=20)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    estado_pago = models.CharField(max_length=20, choices=EstadoPago.choices, default=EstadoPago.PENDIENTE)
    metodo_pago = models.CharField(max_length=50, blank=True)
    # Referencia que enviamos a Wompi en cada intento de pago (unica por intento).
    referencia_pago = models.CharField(max_length=100, blank=True, db_index=True)
    id_transaccion = models.CharField(max_length=100, blank=True)  # id de la transaccion en Wompi
    fecha_pago = models.DateTimeField(null=True, blank=True)  # cuando Wompi confirmo el resultado
    codigo_rastreo = models.CharField(max_length=100, blank=True)
    # Cuando ocurrio cada paso del envio. Los fija services.py; vacio = no ha pasado.
    fecha_envio = models.DateTimeField('enviado el', null=True, blank=True, editable=False)
    fecha_entrega = models.DateTimeField('entregado el', null=True, blank=True, editable=False)
    fecha_cancelacion = models.DateTimeField('cancelado el', null=True, blank=True, editable=False)
    total = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha', '-id']

    def __str__(self):
        return f'Orden #{self.pk} de {self.usuario}'


class ItemOrden(models.Model):
    """Copia congelada de lo comprado: no tiene FK a productos a proposito."""

    orden = models.ForeignKey(Orden, related_name='items', on_delete=models.CASCADE)
    nombre_producto = models.CharField(max_length=150)
    sku = models.CharField(max_length=50)
    talla = models.CharField(max_length=10)
    color = models.CharField(max_length=50)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    # Unidades que de verdad se restaron del stock al aprobarse el pago. Puede ser menor
    # que `cantidad` si hubo sobreventa; al cancelar se repone solo esto.
    unidades_descontadas = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        ordering = ['id']

    @property
    def subtotal(self):
        return self.precio_unitario * self.cantidad

    def __str__(self):
        return f'{self.cantidad} x {self.nombre_producto} ({self.sku})'
