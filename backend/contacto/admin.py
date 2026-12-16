from django.contrib import admin

from .models import MensajeContacto, Suscriptor


class SoloLecturaAdmin(admin.ModelAdmin):
    """El admin consulta estos registros, pero no los crea ni los edita."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(MensajeContacto)
class MensajeContactoAdmin(SoloLecturaAdmin):
    list_display = ('nombre', 'correo', 'fecha')
    search_fields = ('nombre', 'correo', 'mensaje')
    list_filter = ('fecha',)
    date_hierarchy = 'fecha'
    fields = ('nombre', 'correo', 'mensaje', 'fecha')
    readonly_fields = fields


@admin.register(Suscriptor)
class SuscriptorAdmin(SoloLecturaAdmin):
    list_display = ('correo', 'fecha')
    search_fields = ('correo',)
    list_filter = ('fecha',)
    fields = ('correo', 'fecha')
    readonly_fields = fields
