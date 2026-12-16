from django.conf import settings
from django.core.checks import Warning, register

from . import pago_demo


@register()
def pago_demo_sin_llaves(app_configs, **kwargs):
    if settings.PAGO_DEMO and pago_demo.hay_llaves_de_wompi():
        return [Warning(
            'PAGO_DEMO=True se ignora porque hay llaves de Wompi configuradas.',
            hint='Quita las llaves de Wompi para usar la demostración, o quita PAGO_DEMO.',
            id='ordenes.W001',
        )]
    return []
