"""Tests del pago con Wompi: iniciar pago, webhook (firma) y confirmación."""
import hashlib
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from rest_framework.test import APIClient

from carrito.models import Carrito, ItemCarrito
from ordenes import wompi
from ordenes.models import ItemOrden, Orden
from ordenes.services import aplicar_resultado_pago
from productos.models import Producto, VarianteProducto
from usuarios.models import Usuario

URL_ORDENES = '/api/ordenes/'
URL_WEBHOOK = '/api/webhooks/wompi/'
URL_CONFIRMAR = '/api/pagos/wompi/confirmar/'
DATOS_ENVIO = {'direccion_envio': 'Calle 10 # 5-20', 'ciudad_envio': 'Medellín', 'telefono_envio': '3001234567'}

LLAVES = dict(
    WOMPI_PUBLIC_KEY='pub_test_abc',
    WOMPI_PRIVATE_KEY='prv_test_abc',
    WOMPI_EVENTS_SECRET='test_events_secreto',
    WOMPI_INTEGRITY_SECRET='test_integrity_secreto',
    WOMPI_API_URL='https://sandbox.wompi.co/v1',
    WOMPI_REDIRECT_URL='http://127.0.0.1:5500/frontend/pago-resultado.html',
)


@pytest.fixture(autouse=True)
def llaves_wompi(settings):
    for k, v in LLAVES.items():
        setattr(settings, k, v)


# Transacciones que "existen en Wompi": el webhook ya no confía en los datos del evento y
# consulta la transacción por id. evento() registra aquí la transacción que firma.
WOMPI_FALSO = {}


@pytest.fixture(autouse=True)
def wompi_falso():
    WOMPI_FALSO.clear()

    def get(url, headers=None, timeout=None):
        tx = WOMPI_FALSO.get(url.rsplit('/', 1)[-1])
        return RespuestaFalsa(200, tx) if tx else RespuestaFalsa(404)

    with patch('ordenes.wompi.requests.get', side_effect=get):
        yield WOMPI_FALSO


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def usuario(db):
    return Usuario.objects.create_user(correo='cliente@test.com', password='clave12345', nombre='Juan', apellido='Pérez')


@pytest.fixture
def otro(db):
    return Usuario.objects.create_user(correo='otro@test.com', password='clave12345', nombre='Ana', apellido='Gómez')


@pytest.fixture
def producto(db):
    return Producto.objects.create(nombre='Camiseta Básica', precio=Decimal('59900.00'), categoria='camisetas')


@pytest.fixture
def var_m(producto):
    return VarianteProducto.objects.create(producto=producto, talla='M', color='negro', stock=5, sku='CAM-M-NEG')


@pytest.fixture
def var_l(producto):
    return VarianteProducto.objects.create(producto=producto, talla='L', color='blanco', stock=3, sku='CAM-L-BLA')


@pytest.fixture
def orden(api, usuario, var_m):
    """Orden pendiente de 2 x var_m (total 119.800)."""
    carrito, _ = Carrito.objects.get_or_create(usuario=usuario)
    ItemCarrito.objects.create(carrito=carrito, variante=var_m, cantidad=2)
    api.force_authenticate(user=usuario)
    return Orden.objects.get(pk=api.post(URL_ORDENES, DATOS_ENVIO, format='json').data['id_orden'])


def pagar(api, orden):
    r = api.post(f'{URL_ORDENES}{orden.pk}/pagar/')
    assert r.status_code == 200, r.data
    return r.data


def transaccion(referencia, estado='APPROVED', monto=11980000, moneda='COP', id_tx='1234-1610641025-49201'):
    return {
        'id': id_tx, 'amount_in_cents': monto, 'reference': referencia, 'currency': moneda,
        'payment_method_type': 'CARD', 'status': estado, 'customer_email': 'cliente@test.com',
    }


def evento(tx, secreto=LLAVES['WOMPI_EVENTS_SECRET'], timestamp=1530291411, registrar=True):
    if registrar:
        WOMPI_FALSO[tx['id']] = dict(tx)
    props = ['transaction.id', 'transaction.status', 'transaction.amount_in_cents']
    cadena = f"{tx['id']}{tx['status']}{tx['amount_in_cents']}{timestamp}{secreto}"
    return {
        'event': 'transaction.updated',
        'data': {'transaction': tx},
        'environment': 'test',
        'signature': {'properties': props, 'checksum': hashlib.sha256(cadena.encode()).hexdigest().upper()},
        'timestamp': timestamp,
        'sent_at': '2026-12-11T16:45:05.000Z',
    }


# ---------- Firmas (contra los ejemplos de la documentación de Wompi) ----------

def test_firma_de_integridad_coincide_con_el_ejemplo_de_wompi(settings):
    settings.WOMPI_INTEGRITY_SECRET = 'prod_integrity_Z5mMke9x0k8gpErbDqwrJXMqsI6SFli6'
    assert wompi.firma_integridad('sk8-438k4-xmxm392-sn2m2490000', 2490000) == \
        hashlib.sha256(b'sk8-438k4-xmxm392-sn2m2490000' b'2490000COPprod_integrity_Z5mMke9x0k8gpErbDqwrJXMqsI6SFli6').hexdigest()


def test_checksum_del_evento_coincide_con_el_ejemplo_de_wompi(settings):
    settings.WOMPI_EVENTS_SECRET = 'prod_events_OcHnIzeBl5socpwByQ4hA52Em3USQ93Z'
    cadena = '1234-1610641025-49201APPROVED44900001530291411prod_events_OcHnIzeBl5socpwByQ4hA52Em3USQ93Z'
    ev = {
        'data': {'transaction': {'id': '1234-1610641025-49201', 'status': 'APPROVED', 'amount_in_cents': 4490000}},
        'signature': {
            'properties': ['transaction.id', 'transaction.status', 'transaction.amount_in_cents'],
            'checksum': hashlib.sha256(cadena.encode()).hexdigest().upper(),
        },
        'timestamp': 1530291411,
    }
    assert wompi.evento_es_valido(ev)
    ev['data']['transaction']['status'] = 'DECLINED'
    assert not wompi.evento_es_valido(ev)


# ---------- POST /api/ordenes/{id}/pagar/ ----------

def test_pagar_devuelve_url_de_checkout_firmada(api, orden):
    data = pagar(api, orden)
    orden.refresh_from_db()
    assert data['referencia_pago'] == orden.referencia_pago
    assert data['referencia_pago'].startswith(f'WRV-{orden.pk}-')

    url = urlparse(data['url_checkout'])
    assert f'{url.scheme}://{url.netloc}{url.path}' == 'https://checkout.wompi.co/p/'
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert q['public-key'] == 'pub_test_abc'
    assert q['currency'] == 'COP'
    assert q['amount-in-cents'] == '11980000'
    assert q['reference'] == data['referencia_pago']
    assert q['redirect-url'] == LLAVES['WOMPI_REDIRECT_URL']
    assert q['signature:integrity'] == hashlib.sha256(
        f"{data['referencia_pago']}11980000COPtest_integrity_secreto".encode()).hexdigest()


def test_cada_intento_de_pago_usa_una_referencia_nueva(api, orden):
    assert pagar(api, orden)['referencia_pago'] != pagar(api, orden)['referencia_pago']


def test_pagar_no_descuenta_stock(api, orden, var_m):
    pagar(api, orden)
    var_m.refresh_from_db()
    assert var_m.stock == 5


def test_pagar_avisa_si_un_producto_se_agoto_entre_la_orden_y_el_pago(api, orden, var_m):
    var_m.stock = 1
    var_m.save()
    r = api.post(f'{URL_ORDENES}{orden.pk}/pagar/')
    assert r.status_code == 400
    assert 'solo hay 1' in r.data['items'][0]


def test_pagar_avisa_si_el_producto_se_desactivo(api, orden, producto):
    producto.activo = False
    producto.save()
    r = api.post(f'{URL_ORDENES}{orden.pk}/pagar/')
    assert r.status_code == 400
    assert 'ya no está disponible' in r.data['items'][0]


def test_no_se_paga_una_orden_ajena(api, otro, orden):
    api.force_authenticate(user=otro)
    assert api.post(f'{URL_ORDENES}{orden.pk}/pagar/').status_code == 404


def test_no_se_paga_una_orden_ya_pagada_o_cancelada(api, orden):
    Orden.objects.filter(pk=orden.pk).update(estado_pago=Orden.EstadoPago.APROBADO)
    assert api.post(f'{URL_ORDENES}{orden.pk}/pagar/').status_code == 400
    Orden.objects.filter(pk=orden.pk).update(estado_pago=Orden.EstadoPago.PENDIENTE, estado=Orden.Estado.CANCELADO)
    assert api.post(f'{URL_ORDENES}{orden.pk}/pagar/').status_code == 400


def test_se_puede_reintentar_despues_de_un_rechazo(api, orden):
    ref = pagar(api, orden)['referencia_pago']
    assert APIClient().post(URL_WEBHOOK, evento(transaccion(ref, 'DECLINED')), format='json').status_code == 200
    orden.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.RECHAZADO
    pagar(api, orden)
    orden.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE


def test_pagar_sin_llaves_configuradas_responde_503(api, orden, settings):
    settings.WOMPI_INTEGRITY_SECRET = ''
    assert api.post(f'{URL_ORDENES}{orden.pk}/pagar/').status_code == 503


def test_pagar_exige_autenticacion(orden):
    assert APIClient().post(f'{URL_ORDENES}{orden.pk}/pagar/').status_code == 401


# ---------- POST /api/webhooks/wompi/ ----------

def test_webhook_aprobado_descuenta_stock_y_limpia_el_carrito(api, usuario, orden, var_m, var_l):
    ref = pagar(api, orden)['referencia_pago']
    # Mientras pagaba, el cliente agregó otra cosa: debe conservarse.
    ItemCarrito.objects.create(carrito=usuario.carrito, variante=var_l, cantidad=1)

    r = APIClient().post(URL_WEBHOOK, evento(transaccion(ref)), format='json')
    assert r.status_code == 200

    orden.refresh_from_db()
    var_m.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.APROBADO
    assert orden.id_transaccion == '1234-1610641025-49201'
    assert orden.metodo_pago == 'CARD'
    assert orden.fecha_pago is not None
    assert orden.estado == Orden.Estado.PENDIENTE  # el envío lo avanza el admin
    assert var_m.stock == 3
    assert list(ItemCarrito.objects.filter(carrito__usuario=usuario).values_list('variante__sku', flat=True)) == ['CAM-L-BLA']


def test_webhook_repetido_no_descuenta_dos_veces(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    ev = evento(transaccion(ref))
    APIClient().post(URL_WEBHOOK, ev, format='json')
    APIClient().post(URL_WEBHOOK, ev, format='json')
    var_m.refresh_from_db()
    assert var_m.stock == 3


@pytest.mark.parametrize('estado', ['DECLINED', 'VOIDED', 'ERROR'])
def test_webhook_rechazado_no_toca_stock_ni_carrito(api, usuario, orden, var_m, estado):
    ref = pagar(api, orden)['referencia_pago']
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref, estado)), format='json')
    orden.refresh_from_db()
    var_m.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.RECHAZADO
    assert var_m.stock == 5
    assert ItemCarrito.objects.filter(carrito__usuario=usuario).count() == 1


def test_webhook_pendiente_no_cambia_nada(api, orden):
    ref = pagar(api, orden)['referencia_pago']
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref, 'PENDING')), format='json')
    orden.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE


def test_webhook_con_firma_invalida_es_rechazado(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    r = APIClient().post(URL_WEBHOOK, evento(transaccion(ref), secreto='secreto-falso'), format='json')
    assert r.status_code == 400
    orden.refresh_from_db()
    var_m.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE
    assert var_m.stock == 5


def test_webhook_con_datos_alterados_despues_de_firmar(api, orden):
    ref = pagar(api, orden)['referencia_pago']
    ev = evento(transaccion(ref, 'DECLINED'))
    ev['data']['transaction']['status'] = 'APPROVED'
    assert APIClient().post(URL_WEBHOOK, ev, format='json').status_code == 400


def test_webhook_sin_firma_es_rechazado(db):
    assert APIClient().post(URL_WEBHOOK, {'event': 'transaction.updated'}, format='json').status_code == 400


def test_webhook_no_usa_jwt(api, orden):
    ref = pagar(api, orden)['referencia_pago']
    cliente = APIClient()
    cliente.credentials(HTTP_AUTHORIZATION='Bearer token-invalido')
    assert cliente.post(URL_WEBHOOK, evento(transaccion(ref)), format='json').status_code == 200


def test_webhook_con_monto_distinto_no_aprueba(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref, monto=100)), format='json')
    orden.refresh_from_db()
    var_m.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE
    assert var_m.stock == 5


def test_aprobacion_de_un_intento_anterior_se_registra(api, orden, var_m):
    # Pagó con PSE (queda en proceso), reintentó, y luego el primer intento se aprobó:
    # el cobro ocurrió, así que la orden debe quedar pagada.
    ref_viejo = pagar(api, orden)['referencia_pago']
    pagar(api, orden)
    assert APIClient().post(URL_WEBHOOK, evento(transaccion(ref_viejo)), format='json').status_code == 200
    orden.refresh_from_db()
    var_m.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.APROBADO
    assert orden.referencia_pago == ref_viejo
    assert var_m.stock == 3


def test_rechazo_de_un_intento_anterior_no_pisa_el_intento_actual(api, orden):
    ref_viejo = pagar(api, orden)['referencia_pago']
    ref_nuevo = pagar(api, orden)['referencia_pago']
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref_viejo, 'DECLINED')), format='json')
    orden.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE
    assert orden.referencia_pago == ref_nuevo


def test_dos_intentos_aprobados_descuentan_stock_una_sola_vez(api, orden, var_m):
    ref_1 = pagar(api, orden)['referencia_pago']
    ref_2 = pagar(api, orden)['referencia_pago']
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref_1, id_tx='tx-1')), format='json')
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref_2, id_tx='tx-2')), format='json')
    var_m.refresh_from_db()
    assert var_m.stock == 3


def test_referencia_con_formato_ajeno_se_ignora(api, orden):
    pagar(api, orden)
    APIClient().post(URL_WEBHOOK, evento(transaccion(f'OTRA-{orden.pk}-ABCDEF12')), format='json')
    orden.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE


def test_webhook_de_referencia_desconocida_responde_200(db):
    # 200 para que Wompi no reintente un evento que nunca vamos a poder aplicar.
    assert APIClient().post(URL_WEBHOOK, evento(transaccion('OTRA-REF')), format='json').status_code == 200


def test_pago_aprobado_de_orden_cancelada_no_descuenta_stock(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    api.patch(f'{URL_ORDENES}{orden.pk}/cancelar/')
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref)), format='json')
    orden.refresh_from_db()
    var_m.refresh_from_db()
    assert orden.estado == Orden.Estado.CANCELADO
    assert orden.estado_pago == Orden.EstadoPago.APROBADO
    assert var_m.stock == 5


def test_agotado_entre_el_pago_y_la_confirmacion_no_deja_stock_negativo(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    var_m.stock = 1
    var_m.save()
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref)), format='json')
    var_m.refresh_from_db()
    assert var_m.stock == 0


def test_cancelar_tras_una_sobreventa_repone_solo_lo_descontado(api, orden, var_m):
    # Stock 1 y orden de 2: al aprobarse se descuenta 1 (queda en 0). Cancelar debe
    # devolver ese 1, no los 2 pedidos.
    ref = pagar(api, orden)['referencia_pago']
    var_m.stock = 1
    var_m.save()
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref)), format='json')
    var_m.refresh_from_db()
    assert var_m.stock == 0
    assert ItemOrden.objects.get(orden=orden).unidades_descontadas == 1

    assert api.patch(f'{URL_ORDENES}{orden.pk}/cancelar/').status_code == 200
    var_m.refresh_from_db()
    assert var_m.stock == 1


def test_cancelar_despues_del_pago_repone_el_stock(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    APIClient().post(URL_WEBHOOK, evento(transaccion(ref)), format='json')
    api.patch(f'{URL_ORDENES}{orden.pk}/cancelar/')
    var_m.refresh_from_db()
    assert var_m.stock == 5


# ---------- Avisos reusados en otra orden ----------

@pytest.fixture
def orden_de_otro(otro, var_m):
    """Orden pendiente de otro cliente con el mismo total que `orden` (2 x var_m)."""
    api_otro = APIClient()
    carrito, _ = Carrito.objects.get_or_create(usuario=otro)
    ItemCarrito.objects.create(carrito=carrito, variante=var_m, cantidad=2)
    api_otro.force_authenticate(user=otro)
    orden = Orden.objects.get(pk=api_otro.post(URL_ORDENES, DATOS_ENVIO, format='json').data['id_orden'])
    return api_otro, orden


def test_aviso_real_con_la_referencia_cambiada_no_aprueba_otra_orden(api, orden, orden_de_otro, var_m):
    api_otro, orden_b = orden_de_otro
    ref_a = pagar(api, orden)['referencia_pago']
    ref_b = pagar(api_otro, orden_b)['referencia_pago']

    # Se paga la orden A: Wompi registra la transacción real con la referencia de A.
    tx_real = transaccion(ref_a)
    APIClient().post(URL_WEBHOOK, evento(tx_real), format='json')

    # Alguien reenvía ese aviso cambiando solo la referencia. El checksum no cubre
    # `reference`, así que la firma sigue siendo válida.
    reusado = evento({**tx_real, 'reference': ref_b}, registrar=False)
    assert APIClient().post(URL_WEBHOOK, reusado, format='json').status_code == 200

    orden.refresh_from_db()
    orden_b.refresh_from_db()
    var_m.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.APROBADO
    assert orden_b.estado_pago == Orden.EstadoPago.PENDIENTE
    assert var_m.stock == 3  # solo se descontó la compra real


def test_una_transaccion_ya_registrada_no_se_aplica_a_otra_orden(api, orden, orden_de_otro, var_m):
    # Defensa en el servicio, aunque los datos vengan de Wompi.
    api_otro, orden_b = orden_de_otro
    ref_a = pagar(api, orden)['referencia_pago']
    ref_b = pagar(api_otro, orden_b)['referencia_pago']
    aplicar_resultado_pago(transaccion(ref_a, id_tx='tx-unica'))
    aplicar_resultado_pago(transaccion(ref_b, id_tx='tx-unica'))

    orden_b.refresh_from_db()
    var_m.refresh_from_db()
    assert orden_b.estado_pago == Orden.EstadoPago.PENDIENTE
    assert orden_b.id_transaccion == ''
    assert var_m.stock == 3


def test_webhook_de_transaccion_que_no_existe_en_wompi_no_cambia_nada(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    r = APIClient().post(URL_WEBHOOK, evento(transaccion(ref), registrar=False), format='json')
    assert r.status_code == 200
    orden.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE


def test_webhook_pide_reintento_si_wompi_no_responde(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    with patch('ordenes.wompi.requests.get', side_effect=requests.ConnectionError):
        r = APIClient().post(URL_WEBHOOK, evento(transaccion(ref)), format='json')
    assert r.status_code == 503
    orden.refresh_from_db()
    assert orden.estado_pago == Orden.EstadoPago.PENDIENTE


# ---------- POST /api/pagos/wompi/confirmar/ ----------

class RespuestaFalsa:
    def __init__(self, status_code, data=None):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._data = data

    def json(self):
        return {'data': self._data}


def test_confirmar_consulta_a_wompi_con_la_llave_privada(api, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    with patch('ordenes.wompi.requests.get', return_value=RespuestaFalsa(200, transaccion(ref))) as get:
        r = api.post(URL_CONFIRMAR, {'id_transaccion': '1234-1610641025-49201'}, format='json')
    assert r.status_code == 200
    assert r.data['estado_pago'] == 'Aprobado'
    get.assert_called_once()
    assert get.call_args.args[0] == 'https://sandbox.wompi.co/v1/transactions/1234-1610641025-49201'
    assert get.call_args.kwargs['headers'] == {'Authorization': 'Bearer prv_test_abc'}
    var_m.refresh_from_db()
    assert var_m.stock == 3


def test_confirmar_pago_de_otro_usuario_responde_404(api, otro, orden, var_m):
    ref = pagar(api, orden)['referencia_pago']
    api.force_authenticate(user=otro)
    with patch('ordenes.wompi.requests.get', return_value=RespuestaFalsa(200, transaccion(ref))):
        r = api.post(URL_CONFIRMAR, {'id_transaccion': '1234-1610641025-49201'}, format='json')
    assert r.status_code == 404
    var_m.refresh_from_db()
    assert var_m.stock == 5


def test_confirmar_transaccion_inexistente(api, orden):
    with patch('ordenes.wompi.requests.get', return_value=RespuestaFalsa(404)):
        r = api.post(URL_CONFIRMAR, {'id_transaccion': 'no-existe'}, format='json')
    assert r.status_code == 404


def test_confirmar_cuando_wompi_no_responde(api, orden):
    with patch('ordenes.wompi.requests.get', side_effect=requests.ConnectionError):
        r = api.post(URL_CONFIRMAR, {'id_transaccion': 'abc-123'}, format='json')
    assert r.status_code == 502


def test_confirmar_valida_el_id(api, orden):
    assert api.post(URL_CONFIRMAR, {'id_transaccion': '../../admin'}, format='json').status_code == 400
    assert api.post(URL_CONFIRMAR, {}, format='json').status_code == 400
