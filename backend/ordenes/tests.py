from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from carrito.models import Carrito, ItemCarrito
from ordenes.models import ItemOrden, Orden
from productos.models import Producto, VarianteProducto
from usuarios.models import Usuario

URL = '/api/ordenes/'
DATOS_ENVIO = {'direccion_envio': 'Calle 10 # 5-20', 'ciudad_envio': 'Medellín', 'telefono_envio': '3001234567'}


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
def admin(db):
    return Usuario.objects.create_superuser(correo='admin@test.com', password='clave12345', nombre='Admin', apellido='W')


@pytest.fixture
def producto(db):
    return Producto.objects.create(nombre='Camiseta Básica', precio=Decimal('59900.00'), categoria='camisetas')


@pytest.fixture
def var_m(producto):
    return VarianteProducto.objects.create(producto=producto, talla='M', color='negro', stock=5, sku='CAM-M-NEG')


@pytest.fixture
def var_l(producto):
    return VarianteProducto.objects.create(producto=producto, talla='L', color='blanco', stock=3, sku='CAM-L-BLA')


def llenar_carrito(usuario, *pares):
    carrito, _ = Carrito.objects.get_or_create(usuario=usuario)
    for variante, cantidad in pares:
        ItemCarrito.objects.create(carrito=carrito, variante=variante, cantidad=cantidad)


@pytest.fixture
def orden(usuario, var_m, api):
    """Orden pendiente de 2 x var_m creada por la API."""
    llenar_carrito(usuario, (var_m, 2))
    api.force_authenticate(user=usuario)
    return Orden.objects.get(pk=api.post(URL, DATOS_ENVIO, format='json').data['id_orden'])


# ---------- Autenticación ----------

@pytest.mark.parametrize('metodo,url', [
    ('get', URL), ('post', URL), ('get', URL + '1/'), ('patch', URL + '1/estado/'), ('patch', URL + '1/cancelar/'),
])
def test_exigen_autenticacion(api, metodo, url):
    assert getattr(api, metodo)(url, {}, format='json').status_code == 401


# ---------- POST /ordenes/ ----------

def test_crear_orden_desde_el_carrito(api, usuario, var_m, var_l):
    llenar_carrito(usuario, (var_m, 2), (var_l, 1))
    api.force_authenticate(user=usuario)
    r = api.post(URL, DATOS_ENVIO, format='json')
    assert r.status_code == 201
    assert r.data['estado'] == 'Pendiente' and r.data['estado_pago'] == 'Pendiente'
    assert Decimal(r.data['total']) == Decimal('179700.00')
    assert len(r.data['items']) == 2
    assert Orden.objects.get().usuario == usuario


def test_los_datos_del_producto_quedan_congelados(api, usuario, producto, var_m):
    llenar_carrito(usuario, (var_m, 1))
    api.force_authenticate(user=usuario)
    id_orden = api.post(URL, DATOS_ENVIO, format='json').data['id_orden']

    producto.nombre = 'Nombre nuevo'
    producto.precio = Decimal('99999.00')
    producto.save()
    var_m.talla = 'XL'
    var_m.save()

    item = api.get(f'{URL}{id_orden}/').data['items'][0]
    assert item['nombre_producto'] == 'Camiseta Básica'
    assert Decimal(item['precio_unitario']) == Decimal('59900.00')
    assert item['talla'] == 'M' and item['sku'] == 'CAM-M-NEG'


def test_crear_orden_no_descuenta_stock_ni_vacia_el_carrito(api, usuario, var_m):
    llenar_carrito(usuario, (var_m, 2))
    api.force_authenticate(user=usuario)
    api.post(URL, DATOS_ENVIO, format='json')
    var_m.refresh_from_db()
    assert var_m.stock == 5
    assert ItemCarrito.objects.count() == 1


def test_carrito_vacio(api, usuario):
    api.force_authenticate(user=usuario)
    r = api.post(URL, DATOS_ENVIO, format='json')
    assert r.status_code == 400
    assert 'vacío' in str(r.data['detail'])
    assert Orden.objects.count() == 0


def test_avisa_si_un_producto_se_agoto_antes_de_pagar(api, usuario, var_m, var_l):
    llenar_carrito(usuario, (var_m, 2), (var_l, 1))
    var_m.stock = 1
    var_m.save()
    api.force_authenticate(user=usuario)
    r = api.post(URL, DATOS_ENVIO, format='json')
    assert r.status_code == 400
    assert len(r.data['items']) == 1 and 'solo hay 1' in r.data['items'][0]
    assert Orden.objects.count() == 0


def test_variante_agotada_y_producto_desactivado(api, usuario, producto, var_m, var_l):
    llenar_carrito(usuario, (var_m, 1), (var_l, 1))
    var_m.stock = 0
    var_m.save()
    producto.activo = False
    producto.save()
    api.force_authenticate(user=usuario)
    r = api.post(URL, DATOS_ENVIO, format='json')
    assert r.status_code == 400
    assert len(r.data['items']) == 2


@pytest.mark.parametrize('campo', ['direccion_envio', 'ciudad_envio', 'telefono_envio'])
def test_datos_de_envio_obligatorios(api, usuario, var_m, campo):
    llenar_carrito(usuario, (var_m, 1))
    api.force_authenticate(user=usuario)
    datos = {**DATOS_ENVIO}
    datos.pop(campo)
    assert api.post(URL, datos, format='json').status_code == 400
    datos[campo] = ''
    assert api.post(URL, datos, format='json').status_code == 400
    assert Orden.objects.count() == 0


def test_la_orden_solo_usa_el_carrito_del_propio_usuario(api, usuario, otro, var_m):
    llenar_carrito(otro, (var_m, 3))
    api.force_authenticate(user=usuario)
    assert api.post(URL, DATOS_ENVIO, format='json').status_code == 400


# ---------- GET /ordenes/ y /ordenes/{id}/ ----------

def test_cliente_solo_ve_sus_ordenes_y_admin_ve_todas(api, usuario, otro, admin, var_m):
    llenar_carrito(usuario, (var_m, 1))
    llenar_carrito(otro, (var_m, 1))
    for u in (usuario, otro):
        api.force_authenticate(user=u)
        api.post(URL, DATOS_ENVIO, format='json')

    api.force_authenticate(user=usuario)
    lista = api.get(URL).data
    assert len(lista) == 1
    assert set(lista[0]) == {'id_orden', 'estado', 'estado_pago', 'total', 'fecha'}

    api.force_authenticate(user=admin)
    assert len(api.get(URL).data) == 2


def test_detalle_del_dueno_y_del_admin(api, usuario, admin, orden):
    api.force_authenticate(user=usuario)
    r = api.get(f'{URL}{orden.id}/')
    assert r.status_code == 200
    assert r.data['direccion_envio'] == 'Calle 10 # 5-20'
    assert r.data['codigo_rastreo'] == ''
    api.force_authenticate(user=admin)
    assert api.get(f'{URL}{orden.id}/').status_code == 200


def test_detalle_de_orden_ajena_responde_404(api, otro, orden):
    api.force_authenticate(user=otro)
    assert api.get(f'{URL}{orden.id}/').status_code == 404


# ---------- PATCH /ordenes/{id}/cancelar/ ----------

def test_cancelar_orden_pendiente(api, usuario, orden):
    api.force_authenticate(user=usuario)
    r = api.patch(f'{URL}{orden.id}/cancelar/')
    assert r.status_code == 200 and r.data['estado'] == 'Cancelado'


def test_cancelar_orden_pagada_repone_el_stock(api, usuario, orden, var_m):
    # Simula lo que hara el webhook al aprobar: pago aprobado y stock descontado.
    orden.estado_pago = 'Aprobado'
    orden.save()
    orden.items.update(unidades_descontadas=2)
    var_m.stock -= 2
    var_m.save()
    api.force_authenticate(user=usuario)
    assert api.patch(f'{URL}{orden.id}/cancelar/').status_code == 200
    var_m.refresh_from_db()
    assert var_m.stock == 5


def test_cancelar_sin_pago_aprobado_no_toca_el_stock(api, usuario, orden, var_m):
    api.force_authenticate(user=usuario)
    api.patch(f'{URL}{orden.id}/cancelar/')
    var_m.refresh_from_db()
    assert var_m.stock == 5


@pytest.mark.parametrize('estado', ['Enviado', 'Entregado', 'Cancelado'])
def test_no_se_cancela_si_ya_fue_despachada_o_cancelada(api, usuario, orden, estado):
    Orden.objects.filter(pk=orden.pk).update(estado=estado)
    api.force_authenticate(user=usuario)
    assert api.patch(f'{URL}{orden.id}/cancelar/').status_code == 400


def test_no_se_cancela_una_orden_ajena(api, otro, orden):
    api.force_authenticate(user=otro)
    assert api.patch(f'{URL}{orden.id}/cancelar/').status_code == 404
    orden.refresh_from_db()
    assert orden.estado == 'Pendiente'


# ---------- PATCH /ordenes/{id}/estado/ (solo admin) ----------

def pagar(orden):
    Orden.objects.filter(pk=orden.pk).update(estado_pago='Aprobado')


def test_cliente_no_puede_cambiar_el_estado(api, usuario, orden):
    pagar(orden)
    api.force_authenticate(user=usuario)
    assert api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Enviado', 'codigo_rastreo': 'X1'}, format='json').status_code == 403


def test_enviar_exige_pago_aprobado(api, admin, orden):
    api.force_authenticate(user=admin)
    r = api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Enviado', 'codigo_rastreo': 'X1'}, format='json')
    assert r.status_code == 400
    orden.refresh_from_db()
    assert orden.estado == 'Pendiente'


def test_enviar_exige_codigo_de_rastreo(api, admin, orden):
    pagar(orden)
    api.force_authenticate(user=admin)
    assert api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Enviado'}, format='json').status_code == 400
    assert api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Enviado', 'codigo_rastreo': '  '}, format='json').status_code == 400


def test_flujo_completo_pendiente_enviado_entregado(api, admin, usuario, orden):
    pagar(orden)
    api.force_authenticate(user=admin)
    r = api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Enviado', 'codigo_rastreo': 'SERV-123'}, format='json')
    assert r.status_code == 200
    assert r.data == {'id_orden': orden.id, 'estado': 'Enviado', 'codigo_rastreo': 'SERV-123'}
    r = api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Entregado'}, format='json')
    assert r.status_code == 200 and r.data['codigo_rastreo'] == 'SERV-123'
    api.force_authenticate(user=usuario)
    detalle = api.get(f'{URL}{orden.id}/').data
    assert detalle['estado'] == 'Entregado' and detalle['codigo_rastreo'] == 'SERV-123'


@pytest.mark.parametrize('desde,hacia', [
    ('Enviado', 'Pendiente'), ('Entregado', 'Enviado'), ('Entregado', 'Pendiente'), ('Enviado', 'Enviado'),
])
def test_no_se_puede_retroceder_ni_repetir(api, admin, orden, desde, hacia):
    pagar(orden)
    Orden.objects.filter(pk=orden.pk).update(estado=desde)
    api.force_authenticate(user=admin)
    assert api.patch(f'{URL}{orden.id}/estado/', {'estado': hacia, 'codigo_rastreo': 'X'}, format='json').status_code == 400
    orden.refresh_from_db()
    assert orden.estado == desde


def test_no_se_puede_saltar_de_pendiente_a_entregado(api, admin, orden):
    pagar(orden)
    api.force_authenticate(user=admin)
    assert api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Entregado'}, format='json').status_code == 400


def test_orden_cancelada_no_cambia_de_estado(api, admin, orden):
    pagar(orden)
    Orden.objects.filter(pk=orden.pk).update(estado='Cancelado')
    api.force_authenticate(user=admin)
    assert api.patch(f'{URL}{orden.id}/estado/', {'estado': 'Enviado', 'codigo_rastreo': 'X'}, format='json').status_code == 400


@pytest.mark.parametrize('estado', ['Cancelado', 'Perdido', ''])
def test_estado_invalido(api, admin, orden, estado):
    pagar(orden)
    api.force_authenticate(user=admin)
    assert api.patch(f'{URL}{orden.id}/estado/', {'estado': estado}, format='json').status_code == 400


def test_estado_de_orden_inexistente(api, admin):
    api.force_authenticate(user=admin)
    assert api.patch(f'{URL}9999/estado/', {'estado': 'Enviado'}, format='json').status_code == 404


def test_items_de_la_orden_no_dependen_de_borrar_productos(api, usuario, producto, var_m, orden):
    producto.delete()
    api.force_authenticate(user=usuario)
    detalle = api.get(f'{URL}{orden.id}/').data
    assert detalle['items'][0]['nombre_producto'] == 'Camiseta Básica'
    assert ItemOrden.objects.count() == 1


# ---------- Fecha y hora de cada cambio de estado ----------

def fechas(api, orden):
    d = api.get(f'{URL}{orden.pk}/').data
    return d['fecha_envio'], d['fecha_entrega'], d['fecha_cancelacion']


def test_orden_nueva_no_tiene_fechas_de_estado(api, usuario, orden):
    assert fechas(api, orden) == (None, None, None)


def test_enviar_y_entregar_guardan_fecha_y_hora(api, admin, orden):
    pagar(orden)
    api.force_authenticate(user=admin)
    url = f'{URL}{orden.pk}/estado/'
    api.patch(url, {'estado': 'Enviado', 'codigo_rastreo': 'WRV123'}, format='json')
    orden.refresh_from_db()
    enviada = orden.fecha_envio
    assert enviada is not None and orden.fecha_entrega is None

    api.patch(url, {'estado': 'Entregado'}, format='json')
    orden.refresh_from_db()
    assert orden.fecha_envio == enviada  # entregar no pisa la fecha de envío
    assert orden.fecha_entrega >= enviada
    envio, entrega, cancelacion = fechas(api, orden)
    assert envio and entrega and cancelacion is None


def test_cancelar_guarda_fecha_y_hora(api, usuario, orden):
    api.patch(f'{URL}{orden.pk}/cancelar/', format='json')
    envio, entrega, cancelacion = fechas(api, orden)
    assert cancelacion and envio is None and entrega is None


def test_un_cambio_rechazado_no_guarda_fecha(api, admin, orden):
    api.force_authenticate(user=admin)
    r = api.patch(f'{URL}{orden.pk}/estado/', {'estado': 'Enviado', 'codigo_rastreo': 'WRV123'}, format='json')
    assert r.status_code == 400  # sin pago aprobado
    orden.refresh_from_db()
    assert orden.fecha_envio is None


@pytest.mark.parametrize('accion,campo', [
    ('marcar_enviadas', 'fecha_envio'), ('cancelar_ordenes', 'fecha_cancelacion'),
])
def test_las_acciones_del_admin_tambien_guardan_la_fecha(client, admin, orden, accion, campo):
    pagar(orden)
    Orden.objects.filter(pk=orden.pk).update(codigo_rastreo='WRV123')
    client.force_login(admin)
    client.post('/admin/ordenes/orden/', {'action': accion, '_selected_action': [orden.pk]})
    orden.refresh_from_db()
    assert getattr(orden, campo) is not None
