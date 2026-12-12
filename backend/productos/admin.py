from django.contrib import admin
from .models import Producto, VarianteProducto

class VarianteProductoInline(admin.TabularInline):
    model = VarianteProducto
    extra = 1

@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'categoria', 'precio', 'activo', 'fecha_creacion')
    list_filter = ('categoria', 'activo')
    search_fields = ('nombre', 'categoria')
    inlines = [VarianteProductoInline]
    actions = ['desactivar_productos', 'activar_productos']

    @admin.action(description='Desactivar productos seleccionados (no se borran)')
    def desactivar_productos(self, request, queryset):
        actualizados = queryset.update(activo=False)
        self.message_user(request, f'{actualizados} producto(s) desactivado(s).')

    @admin.action(description='Activar productos seleccionados')
    def activar_productos(self, request, queryset):
        actualizados = queryset.update(activo=True)
        self.message_user(request, f'{actualizados} producto(s) activado(s).')

@admin.register(VarianteProducto)
class VarienteProductoAdmin(admin.ModelAdmin):
    list_display = ('producto', 'talla', 'color', 'stock', 'sku')
    search_fields = ('sku',)