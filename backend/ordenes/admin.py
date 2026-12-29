from django.contrib import admin, messages
from rest_framework.exceptions import ValidationError

from .models import ItemOrden, Orden
from .services import cambiar_estado_envio, cancelar_orden


def _texto_error(error: ValidationError) -> str:
    """Aplana el detalle de un ValidationError de DRF en una frase para el panel."""
    detalle = error.detail
    valores = detalle.values() if isinstance(detalle, dict) else [detalle]
    partes = []
    for valor in valores:
        partes.extend(str(v) for v in valor) if isinstance(valor, (list, tuple)) else partes.append(str(valor))
    return ' '.join(partes)


class ItemOrdenInline(admin.TabularInline):
    """Lo comprado, solo lectura: es una copia congelada y no debe editarse."""

    model = ItemOrden
    extra = 0
    can_delete = False
    fields = ('nombre_producto', 'sku', 'talla', 'color', 'precio_unitario', 'cantidad', 'subtotal')
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Orden)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ('id', 'usuario', 'total', 'estado', 'estado_pago', 'codigo_rastreo', 'fecha')
    list_filter = ('estado', 'estado_pago')
    search_fields = ('id', 'usuario__correo', 'usuario__nombre', 'referencia_pago', 'codigo_rastreo')
    date_hierarchy = 'fecha'
    list_select_related = ('usuario',)
    inlines = [ItemOrdenInline]
    actions = ['marcar_enviadas', 'marcar_entregadas', 'cancelar_ordenes']

    # Solo el codigo de rastreo se edita a mano. El estado cambia con las acciones
    # (que respetan el flujo) y el estado del pago lo fija el sistema de pagos.
    readonly_fields = (
        'usuario', 'direccion_envio', 'ciudad_envio', 'telefono_envio', 'estado',
        'estado_pago', 'metodo_pago', 'referencia_pago', 'total', 'fecha',
        'fecha_envio', 'fecha_entrega', 'fecha_cancelacion',
    )
    fields = readonly_fields + ('codigo_rastreo',)

    def has_add_permission(self, request):
        return False  # Las ordenes nacen del carrito, no del panel.

    def has_delete_permission(self, request, obj=None):
        return False  # Se conserva el historial; una orden se cancela, no se borra.

    def _aplicar(self, request, queryset, accion, verbo):
        """Corre `accion` en cada orden y reporta aparte las que no se pudieron cambiar."""
        hechas = 0
        for orden in queryset:
            try:
                accion(orden)
                hechas += 1
            except ValidationError as error:
                self.message_user(request, f'Orden #{orden.pk}: {_texto_error(error)}', messages.ERROR)
        if hechas:
            self.message_user(request, f'{hechas} orden(es) {verbo}.', messages.SUCCESS)

    @admin.action(description='Marcar como Enviado (usa el código de rastreo guardado)')
    def marcar_enviadas(self, request, queryset):
        self._aplicar(
            request, queryset,
            lambda o: cambiar_estado_envio(o, Orden.Estado.ENVIADO, o.codigo_rastreo),
            'marcada(s) como enviada(s)',
        )

    @admin.action(description='Marcar como Entregado')
    def marcar_entregadas(self, request, queryset):
        self._aplicar(
            request, queryset,
            lambda o: cambiar_estado_envio(o, Orden.Estado.ENTREGADO),
            'marcada(s) como entregada(s)',
        )

    @admin.action(description='Cancelar órdenes (repone stock si estaban pagadas)')
    def cancelar_ordenes(self, request, queryset):
        self._aplicar(request, queryset, cancelar_orden, 'cancelada(s)')
