"""Modo de demostración de pagos: reemplaza a Wompi cuando no hay llaves.

Sirve para que cualquiera pueda recorrer la compra completa sin tarjeta y sin que se cobre
nada. Solo cambia la pantalla de pago (frontend/pago-demo.html) y la consulta de la
transacción; el resto (stock, carrito, estados) lo hace services.py igual que con Wompi.

El resultado viaja en el id de la transacción: DEMO-<referencia>-APPROVED|DECLINED. El cliente
puede escribirlo a mano, pero eso equivale a pulsar el botón: en este modo no se cobra. Por eso
nunca convive con las llaves reales: si hay alguna configurada, manda Wompi.
"""
import re
from urllib.parse import urlencode, urljoin

from django.conf import settings

METODO_PAGO = 'DEMO'
PATRON_ID = re.compile(r'^DEMO-(WRV-\d+-[0-9A-F]{8})-(APPROVED|DECLINED)$')


def hay_llaves_de_wompi() -> bool:
    return any((
        settings.WOMPI_PUBLIC_KEY, settings.WOMPI_PRIVATE_KEY,
        settings.WOMPI_EVENTS_SECRET, settings.WOMPI_INTEGRITY_SECRET,
    ))


def activo() -> bool:
    return settings.PAGO_DEMO and not hay_llaves_de_wompi()


def url_checkout(referencia: str) -> str:
    """Página de demostración; está junto a la de resultado (WOMPI_REDIRECT_URL)."""
    pagina = urljoin(settings.WOMPI_REDIRECT_URL, 'pago-demo.html')
    return f'{pagina}?{urlencode({"referencia": referencia})}'


def consultar_transaccion(id_transaccion: str):
    """Equivale a consultar la transacción a Wompi. None si no corresponde a un pago iniciado."""
    from . import wompi
    from .models import Orden

    coincidencia = PATRON_ID.match(id_transaccion)
    if not coincidencia:
        return None
    referencia, estado = coincidencia.groups()
    # Solo vale el último intento de pago: la referencia la genera el backend al azar.
    orden = Orden.objects.filter(referencia_pago=referencia).first()
    if orden is None:
        return None
    return {
        'id': id_transaccion,
        'reference': referencia,
        'status': estado,
        'amount_in_cents': wompi.monto_en_centavos(orden.total),
        'currency': wompi.MONEDA,
        'payment_method_type': METODO_PAGO,
    }
