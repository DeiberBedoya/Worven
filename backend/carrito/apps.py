from django.apps import AppConfig


class CarritoConfig(AppConfig):
    name = 'carrito'

    def ready(self):
        from . import signals  # noqa: F401
