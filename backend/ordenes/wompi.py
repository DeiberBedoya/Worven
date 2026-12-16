"""Cliente mínimo de Wompi (no hay SDK oficial en Python).

Solo contiene lo que habla con Wompi: firmas y llamadas HTTP. Las reglas de
negocio (qué pasa con la orden y el stock) viven en services.py.

Documentación: https://docs.wompi.co/docs/colombia/widget-checkout-web/
               https://docs.wompi.co/docs/colombia/eventos/
"""
import hashlib
import hmac
from decimal import Decimal
from urllib.parse import urlencode

import requests
from django.conf import settings

from . import pago_demo

MONEDA = 'COP'
TIMEOUT_SEG = 10


class WompiNoConfigurado(Exception):
    """Faltan llaves de Wompi en el .env."""


class WompiNoDisponible(Exception):
    """Wompi no respondió o respondió con error."""


def _exigir(*nombres):
    faltantes = [n for n in nombres if not getattr(settings, n, '')]
    if faltantes:
        raise WompiNoConfigurado(f'Faltan variables de entorno: {", ".join(faltantes)}')


def monto_en_centavos(total: Decimal) -> int:
    return int((Decimal(total) * 100).quantize(Decimal('1')))


def firma_integridad(referencia: str, monto_centavos: int, moneda: str = MONEDA) -> str:
    """SHA256 de <referencia><monto><moneda><secreto de integridad>."""
    _exigir('WOMPI_INTEGRITY_SECRET')
    cadena = f'{referencia}{monto_centavos}{moneda}{settings.WOMPI_INTEGRITY_SECRET}'
    return hashlib.sha256(cadena.encode('utf-8')).hexdigest()


def url_checkout(referencia: str, monto_centavos: int, correo_cliente: str = '') -> str:
    """URL del Web Checkout de Wompi a la que el frontend redirige al cliente."""
    if pago_demo.activo():
        return pago_demo.url_checkout(referencia)
    _exigir('WOMPI_PUBLIC_KEY', 'WOMPI_INTEGRITY_SECRET')
    parametros = {
        'public-key': settings.WOMPI_PUBLIC_KEY,
        'currency': MONEDA,
        'amount-in-cents': monto_centavos,
        'reference': referencia,
        'signature:integrity': firma_integridad(referencia, monto_centavos),
        'redirect-url': settings.WOMPI_REDIRECT_URL,
    }
    if correo_cliente:
        parametros['customer-data:email'] = correo_cliente
    return f'{settings.WOMPI_CHECKOUT_URL}?{urlencode(parametros)}'


def _leer_ruta(datos: dict, ruta: str):
    valor = datos
    for parte in ruta.split('.'):
        if not isinstance(valor, dict) or parte not in valor:
            return None
        valor = valor[parte]
    return valor


def evento_es_valido(evento: dict) -> bool:
    """Valida el checksum de un evento del webhook.

    SHA256 de: valores de signature.properties (en orden, leídos de `data`)
    + timestamp + secreto de eventos. Wompi lo envía en mayúsculas.
    """
    _exigir('WOMPI_EVENTS_SECRET')
    try:
        firma = evento['signature']
        propiedades = firma['properties']
        checksum = str(firma['checksum'])
        timestamp = evento['timestamp']
        datos = evento['data']
    except (KeyError, TypeError):
        return False
    if not isinstance(propiedades, list) or not propiedades:
        return False

    valores = []
    for prop in propiedades:
        valor = _leer_ruta(datos, str(prop))
        if valor is None:
            return False
        valores.append(str(valor))

    cadena = ''.join(valores) + str(timestamp) + settings.WOMPI_EVENTS_SECRET
    esperado = hashlib.sha256(cadena.encode('utf-8')).hexdigest()
    return hmac.compare_digest(esperado.lower(), checksum.lower())


def consultar_transaccion(id_transaccion: str):
    """GET /transactions/{id} con la llave privada.

    Devuelve el objeto `data` de Wompi, o None si la transacción no existe.
    """
    if pago_demo.activo():
        return pago_demo.consultar_transaccion(id_transaccion)
    _exigir('WOMPI_PRIVATE_KEY')
    try:
        resp = requests.get(
            f'{settings.WOMPI_API_URL.rstrip("/")}/transactions/{id_transaccion}',
            headers={'Authorization': f'Bearer {settings.WOMPI_PRIVATE_KEY}'},
            timeout=TIMEOUT_SEG,
        )
    except requests.RequestException as exc:
        raise WompiNoDisponible('No se pudo contactar a Wompi.') from exc
    if resp.status_code == 404:
        return None
    if not resp.ok:
        raise WompiNoDisponible(f'Wompi respondió {resp.status_code}.')
    return resp.json().get('data')
