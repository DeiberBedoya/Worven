from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Carrito


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def crear_carrito_al_registrar_usuario(sender, instance, created, **kwargs):
    """Cada usuario nuevo recibe su carrito (relación 1 a 1)."""
    if created:
        Carrito.objects.get_or_create(usuario=instance)
