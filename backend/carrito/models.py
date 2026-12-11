from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from productos.models import VarianteProducto


class Carrito(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='carrito',
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Carrito de {self.usuario}'


class ItemCarrito(models.Model):
    carrito = models.ForeignKey(Carrito, related_name='items', on_delete=models.CASCADE)
    variante = models.ForeignKey(VarianteProducto, related_name='items_carrito', on_delete=models.CASCADE)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['carrito', 'variante'], name='unico_variante_por_carrito'),
            models.CheckConstraint(condition=models.Q(cantidad__gte=1), name='cantidad_item_minima_1'),
        ]

    @property
    def subtotal(self):
        # El precio vive en el producto: se calcula en vivo, no se almacena.
        return self.variante.producto.precio * self.cantidad

    def __str__(self):
        return f'{self.cantidad} x {self.variante}'
