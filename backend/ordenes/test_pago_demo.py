"""Tests del modo de demostración de pagos (PAGO_DEMO)."""
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from carrito.models import Carrito, ItemCarrito
from ordenes.checks import pago_demo_sin_llaves
from ordenes.models import Orden
from productos.models import Producto, VarianteProducto
from usuarios.models import Usuario

LLAVES = ['WOMPI_PUBLIC_KEY', 'WOMPI_PRIVATE_KEY', 'WOMPI_EVENTS_SECRET', 'WOMPI_INTEGRITY_SECRET']
URL_CONFIRMAR = '/api/pagos/wompi/confirmar/'


@pytest.fixture(autouse=True)
def modo_demo(settings):
    settings.PAGO_DEMO = True
    settings.WOMPI_REDIRECT_URL = 'https://tienda.test/pago-resultado.html'
    for llave in LLAVES:
        setattr(settings, llave, '')


@pytest.fixture
def usuario(db):
    return Usuario.objects.create_user(correo='cliente@test.com', password='clave12345', nombre='Juan', apellido='Pérez')


@pytest.fixture
def api(usuario):
    cliente = APIClient()
    cliente.force_authenticate(user=usuario)
    return cliente


@pytest.fixture
def variante(db):
    producto = Producto.objects.create(nombre='Camiseta', precio=Decimal('59900.00'), categoria='hombre')
    return VarianteProducto.objects.create(producto=producto, talla='M', color='negro', stock=5, sku='CAM-M')


@pytest.fixture
def orden(api, usuario, variante):
    carrito, _ = Carrito.objects.get_or_create(usuario=usuario)
    ItemCarrito.objects.create(carrito=carrito, variante=variante, cantidad=2)
    datos = {'direccion_envio': 'Calle 10', 'ciudad_envio': 'Medellín', 'telefono_envio': '3001234567'}
    return Orden.objects.get(pk=api.post('/api/ordenes/', datos, format='json').data['id_orden'])


def pagar(api, orden):
    r = api.post(f'/api/ordenes/{orden.pk}/pagar/')
    assert r.status_code == 200, r.data
    return r.data


def confirmar(api, referencia, estado='APPROVED'):
    return api.post(URL_CONFIRMAR, {'id_transaccion': f'DEMO-{referencia}-{estado}'}, format='json')


def test_pagar_lleva_a_la_pagina_de_demostracion(api, orden):
    datos = pagar(api, orden)
    assert datos['url_checkout'] == f'https://tienda.test/pago-demo.html?referencia={datos["referencia_pago"]}'


def test_aprobar_descuenta_stock_una_sola_vez_y_limpia_el_carrito(api, usuario, orden, variante):
    ref = pagar(api, orden)['referencia_pago']
    for _ in range(2):
        assert confirmar(api, ref).data['estado_pago'] == 'Aprobado'
    variante.refresh_from_db()
    orden.refresh_from_db()
    assert variante.stock == 3
    assert orden.metodo_pago == 'DEMO'
    assert not ItemCarrito.objects.filter(carrito__usuario=usuario).exists()


def test_rechazar_conserva_stock_y_carrito_y_permite_reintentar(api, usuario, orden, variante):
    ref = pagar(api, orden)['referencia_pago']
    assert confirmar(api, ref, 'DECLINED').data['estado_pago'] == 'Rechazado'
    variante.refresh_from_db()
    assert variante.stock == 5
    assert ItemCarrito.objects.filter(carrito__usuario=usuario).exists()

    nueva = pagar(api, orden)['referencia_pago']
    assert confirmar(api, ref).status_code == 404  # el intento anterior ya no vale
    assert confirmar(api, nueva).data['estado_pago'] == 'Aprobado'


def test_no_se_aprueba_el_pedido_de_otro_usuario(api, orden, variante):
    ref = pagar(api, orden)['referencia_pago']
    otro = Usuario.objects.create_user(correo='otro@test.com', password='clave12345', nombre='Ana', apellido='Gómez')
    api.force_authenticate(user=otro)
    assert confirmar(api, ref).status_code == 404
    variante.refresh_from_db()
    assert variante.stock == 5


@pytest.mark.parametrize('id_tx', ['1234-1610641025-49201', 'DEMO-WRV-1-00000000-APPROVED', 'DEMO-', 'DEMO--APPROVED'])
def test_id_inventado_o_sin_pago_iniciado_responde_404(api, orden, id_tx):
    assert api.post(URL_CONFIRMAR, {'id_transaccion': id_tx}, format='json').status_code == 404


@pytest.mark.parametrize('llave', LLAVES)
def test_con_cualquier_llave_de_wompi_la_demostracion_no_funciona(api, orden, variante, settings, llave):
    ref = pagar(api, orden)['referencia_pago']
    setattr(settings, llave, 'valor')
    # Con la llave privada puesta se consultaría a Wompi: se apunta a un puerto cerrado.
    settings.WOMPI_API_URL = 'http://127.0.0.1:9/v1'
    assert confirmar(api, ref).status_code in (502, 503)
    assert api.get('/api/pagos/modo/').data == {'demo': False}
    variante.refresh_from_db()
    assert variante.stock == 5


def test_apagado_responde_503(api, orden, settings):
    ref = pagar(api, orden)['referencia_pago']
    settings.PAGO_DEMO = False
    assert api.post(f'/api/ordenes/{orden.pk}/pagar/').status_code == 503
    assert confirmar(api, ref).status_code == 503


def test_el_webhook_no_funciona_en_demostracion(db):
    assert APIClient().post('/api/webhooks/wompi/', {}, format='json').status_code == 503


def test_modo_es_publico(db, settings):
    assert APIClient().get('/api/pagos/modo/').data == {'demo': True}
    settings.PAGO_DEMO = False
    assert APIClient().get('/api/pagos/modo/').data == {'demo': False}


def test_se_avisa_si_hay_llaves_y_demostracion_a_la_vez(settings):
    assert pago_demo_sin_llaves(None) == []
    settings.WOMPI_PUBLIC_KEY = 'pub_test_abc'
    assert [a.id for a in pago_demo_sin_llaves(None)] == ['ordenes.W001']
