from django.apps import AppConfig


class OrdenesConfig(AppConfig):
    name = 'ordenes'

    def ready(self):
        from . import checks  # noqa: F401  (registra la revisión de PAGO_DEMO)
