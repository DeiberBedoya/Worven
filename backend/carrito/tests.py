from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from carrito.models import Carrito, ItemCarrito
from productos.models import Producto, VarianteProducto
from usuarios.models import Usuario

URL_CARRITO = '/api/carritos/me/'
URL_ITEMS = '/api/carritos/items/'


@pytest.fixture
def cliente_api():
    return APIClient()


@pytest.fixture
def usuario(db):
    return Usuario.objects.create_user(
        correo='cliente@test.com', password='clave12345', nombre='Juan', apellido='Pérez',
    )


@pytest.fixture
def otro_usuario(db):
    return Usuario.objects.create_user(
        correo='otro@test.com', password='clave12345', nombre='Ana', apellido='Gómez',
    )


@pytest.fixture
def cliente_auth(cliente_api, usuario):
    cliente_api.force_authenticate(user=usuario)
    return cliente_api


@pytest.fixture
def producto(db):
    return Producto.objects.create(nombre='Camiseta Básica', precio=Decimal('59900.00'), categoria='camisetas')


@pytest.fixture
def variante(producto):
    return VarianteProducto.objects.create(producto=producto, talla='M', color='negro', stock=5, sku='CAM-M-NEG')


@pytest.fixture
def variante_l(producto):
    return VarianteProducto.objects.create(producto=producto, talla='L', color='blanco', stock=3, sku='CAM-L-BLA')


# ---------- Creación automática ----------

def test_carrito_se_crea_al_registrar_usuario(usuario):
    assert Carrito.objects.filter(usuario=usuario).count() == 1


def test_superusuario_tambien_recibe_carrito(db):
    admin = Usuario.objects.create_superuser(correo='a@test.com', password='x12345678', nombre='A', apellido='B')
    assert hasattr(admin, 'carrito')


def test_un_usuario_no_puede_tener_dos_carritos(usuario):
    with pytest.raises(IntegrityError), transaction.atomic():
        Carrito.objects.create(usuario=usuario)


# ---------- Autenticación ----------

@pytest.mark.parametrize('metodo,url', [
    ('get', URL_CARRITO), ('post', URL_ITEMS), ('delete', URL_ITEMS),
    ('patch', URL_ITEMS + '1/'), ('delete', URL_ITEMS + '1/'),
])
def test_endpoints_exigen_autenticacion(cliente_api, metodo, url):
    respuesta = getattr(cliente_api, metodo)(url, {}, format='json')
    assert respuesta.status_code == 401


# ---------- GET /carritos/me/ ----------

def test_carrito_vacio(cliente_auth):
    r = cliente_auth.get(URL_CARRITO)
    assert r.status_code == 200
    assert r.data['items'] == []
    assert Decimal(r.data['total']) == 0
    assert r.data['cantidad_items'] == 0


def test_ver_carrito_calcula_subtotales_total_y_contador(cliente_auth, variante, variante_l):
    cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 2}, format='json')
    cliente_auth.post(URL_ITEMS, {'id_variante': variante_l.id, 'cantidad': 1}, format='json')
    r = cliente_auth.get(URL_CARRITO)
    assert r.status_code == 200
    assert len(r.data['items']) == 2
    primero = r.data['items'][0]
    assert primero['nombre'] == 'Camiseta Básica'
    assert primero['talla'] == 'M' and primero['color'] == 'negro'
    assert Decimal(primero['subtotal']) == Decimal('119800.00')
    assert Decimal(r.data['total']) == Decimal('179700.00')
    assert r.data['cantidad_items'] == 3


# ---------- POST /carritos/items/ ----------

def test_agregar_item(cliente_auth, variante):
    r = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 2}, format='json')
    assert r.status_code == 201
    assert r.data['id_variante'] == variante.id
    assert r.data['cantidad'] == 2
    assert Decimal(r.data['subtotal']) == Decimal('119800.00')


def test_agregar_la_misma_variante_suma_la_cantidad(cliente_auth, variante):
    cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 2}, format='json')
    r = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json')
    assert r.status_code == 200
    assert r.data['cantidad'] == 3
    assert ItemCarrito.objects.count() == 1


def test_no_se_puede_superar_el_stock_de_la_variante(cliente_auth, variante):
    r = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 6}, format='json')
    assert r.status_code == 400
    assert 'cantidad' in r.data
    assert ItemCarrito.objects.count() == 0


def test_sumar_no_puede_superar_el_stock(cliente_auth, variante):
    cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 4}, format='json')
    r = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 2}, format='json')
    assert r.status_code == 400
    assert ItemCarrito.objects.get().cantidad == 4


def test_el_stock_es_por_variante_no_por_producto(cliente_auth, variante, variante_l):
    # 5 de la M y 3 de la L: 8 en total del producto, pero la L solo admite 3.
    assert cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 5}, format='json').status_code == 201
    assert cliente_auth.post(URL_ITEMS, {'id_variante': variante_l.id, 'cantidad': 4}, format='json').status_code == 400


def test_variante_agotada(cliente_auth, variante):
    variante.stock = 0
    variante.save()
    r = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json')
    assert r.status_code == 400
    assert 'agotada' in str(r.data['cantidad'])


@pytest.mark.parametrize('cuerpo', [
    {}, {'id_variante': 1}, {'cantidad': 1},
    {'id_variante': 1, 'cantidad': 0}, {'id_variante': 1, 'cantidad': -2},
    {'id_variante': 'abc', 'cantidad': 1}, {'id_variante': 1, 'cantidad': 'x'},
])
def test_datos_invalidos(cliente_auth, variante, cuerpo):
    assert cliente_auth.post(URL_ITEMS, cuerpo, format='json').status_code == 400


def test_variante_inexistente(cliente_auth):
    r = cliente_auth.post(URL_ITEMS, {'id_variante': 9999, 'cantidad': 1}, format='json')
    assert r.status_code == 400
    assert 'id_variante' in r.data


def test_no_se_agrega_variante_de_producto_desactivado(cliente_auth, producto, variante):
    producto.activo = False
    producto.save()
    r = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json')
    assert r.status_code == 400


# ---------- PATCH /carritos/items/{id}/ ----------

def test_modificar_cantidad_recalcula_subtotal_y_total(cliente_auth, variante):
    item_id = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json').data['id_item_carrito']
    r = cliente_auth.patch(f'{URL_ITEMS}{item_id}/', {'cantidad': 4}, format='json')
    assert r.status_code == 200
    assert r.data['cantidad'] == 4
    assert Decimal(r.data['subtotal']) == Decimal('239600.00')
    assert Decimal(cliente_auth.get(URL_CARRITO).data['total']) == Decimal('239600.00')


def test_modificar_no_puede_superar_el_stock(cliente_auth, variante):
    item_id = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json').data['id_item_carrito']
    r = cliente_auth.patch(f'{URL_ITEMS}{item_id}/', {'cantidad': 6}, format='json')
    assert r.status_code == 400
    assert ItemCarrito.objects.get().cantidad == 1


@pytest.mark.parametrize('cantidad', [0, -1, 'abc'])
def test_modificar_con_cantidad_invalida(cliente_auth, variante, cantidad):
    item_id = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json').data['id_item_carrito']
    assert cliente_auth.patch(f'{URL_ITEMS}{item_id}/', {'cantidad': cantidad}, format='json').status_code == 400


# ---------- DELETE ----------

def test_eliminar_item_recalcula_total(cliente_auth, variante, variante_l):
    id_m = cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json').data['id_item_carrito']
    cliente_auth.post(URL_ITEMS, {'id_variante': variante_l.id, 'cantidad': 1}, format='json')
    assert cliente_auth.delete(f'{URL_ITEMS}{id_m}/').status_code == 204
    r = cliente_auth.get(URL_CARRITO)
    assert len(r.data['items']) == 1
    assert Decimal(r.data['total']) == Decimal('59900.00')


def test_item_inexistente_responde_404(cliente_auth):
    assert cliente_auth.delete(f'{URL_ITEMS}9999/').status_code == 404
    assert cliente_auth.patch(f'{URL_ITEMS}9999/', {'cantidad': 1}, format='json').status_code == 404


def test_vaciar_carrito(cliente_auth, variante, variante_l):
    cliente_auth.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json')
    cliente_auth.post(URL_ITEMS, {'id_variante': variante_l.id, 'cantidad': 1}, format='json')
    assert cliente_auth.delete(URL_ITEMS).status_code == 204
    assert cliente_auth.get(URL_CARRITO).data['items'] == []


# ---------- Aislamiento entre usuarios ----------

def test_no_se_puede_tocar_el_item_de_otro_usuario(cliente_api, usuario, otro_usuario, variante):
    cliente_api.force_authenticate(user=usuario)
    item_id = cliente_api.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json').data['id_item_carrito']

    cliente_api.force_authenticate(user=otro_usuario)
    assert cliente_api.patch(f'{URL_ITEMS}{item_id}/', {'cantidad': 2}, format='json').status_code == 404
    assert cliente_api.delete(f'{URL_ITEMS}{item_id}/').status_code == 404
    assert ItemCarrito.objects.get().cantidad == 1


def test_vaciar_solo_afecta_al_carrito_propio(cliente_api, usuario, otro_usuario, variante):
    for u in (usuario, otro_usuario):
        cliente_api.force_authenticate(user=u)
        cliente_api.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 1}, format='json')
    cliente_api.delete(URL_ITEMS)
    assert ItemCarrito.objects.count() == 1
    assert ItemCarrito.objects.get().carrito.usuario == usuario


# ---------- Persistencia (HU-03 criterio 4) ----------

def test_el_carrito_persiste_tras_cerrar_sesion_y_volver_a_entrar(cliente_api, usuario, variante):
    r = cliente_api.post('/api/auth/login/', {'correo': 'cliente@test.com', 'password': 'clave12345'}, format='json')
    assert r.status_code == 200
    cliente_api.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    cliente_api.post(URL_ITEMS, {'id_variante': variante.id, 'cantidad': 2}, format='json')

    cliente_api.credentials()  # "cierra sesión": sin token
    r2 = cliente_api.post('/api/auth/login/', {'correo': 'cliente@test.com', 'password': 'clave12345'}, format='json')
    cliente_api.credentials(HTTP_AUTHORIZATION=f"Bearer {r2.data['access']}")
    carrito = cliente_api.get(URL_CARRITO).data
    assert carrito['cantidad_items'] == 2
    assert len(carrito['items']) == 1


def test_usuario_anterior_al_modulo_obtiene_carrito_al_consultarlo(cliente_api, usuario):
    Carrito.objects.filter(usuario=usuario).delete()
    cliente_api.force_authenticate(user=usuario)
    assert cliente_api.get(URL_CARRITO).status_code == 200
    assert Carrito.objects.filter(usuario=usuario).count() == 1


def test_el_carrito_informa_el_stock_y_permite_bajar_a_lo_disponible(cliente_auth, usuario, variante):
    item = ItemCarrito.objects.create(carrito=usuario.carrito, variante=variante, cantidad=4)
    VarianteProducto.objects.filter(pk=variante.pk).update(stock=2)

    assert cliente_auth.get(URL_CARRITO).data['items'][0]['stock'] == 2
    url = f'/api/carritos/items/{item.pk}/'
    assert cliente_auth.patch(url, {'cantidad': 2}, format='json').status_code == 200
