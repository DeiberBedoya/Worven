from decimal import Decimal

import pytest

from ordenes.models import ItemOrden, Orden
from productos.models import Producto, VarianteProducto
from usuarios.models import Usuario

LISTA = '/admin/ordenes/orden/'


@pytest.fixture
def admin_user(db):
    return Usuario.objects.create_superuser(correo='admin@test.com', password='clave12345', nombre='Admin', apellido='W')


@pytest.fixture
def cliente(db):
    return Usuario.objects.create_user(correo='cliente@test.com', password='clave12345', nombre='Juan', apellido='Pérez')


@pytest.fixture
def variante(db):
    p = Producto.objects.create(nombre='Camiseta Básica', precio=Decimal('59900.00'), categoria='camisetas')
    return VarianteProducto.objects.create(producto=p, talla='M', color='negro', stock=5, sku='CAM-M-NEG')


def crear_orden(cliente, **extra):
    orden = Orden.objects.create(
        usuario=cliente, direccion_envio='Calle 1', ciudad_envio='Cali', telefono_envio='300', total=Decimal('119800'), **extra,
    )
    ItemOrden.objects.create(
        orden=orden, nombre_producto='Camiseta Básica', sku='CAM-M-NEG', talla='M', color='negro',
        precio_unitario=Decimal('59900'), cantidad=2,
        # Si el pago está aprobado, el webhook ya descontó las 2 unidades.
        unidades_descontadas=2 if extra.get('estado_pago') == 'Aprobado' else 0,
    )
    return orden


def ejecutar(client, accion, *ordenes):
    return client.post(LISTA, {'action': accion, '_selected_action': [o.pk for o in ordenes]}, follow=True)


def mensajes(respuesta):
    return [str(m) for m in respuesta.context['messages']]


class TestAcceso:
    def test_cliente_no_ve_ordenes(self, client, cliente):
        client.force_login(cliente)
        assert client.get(LISTA).status_code == 302

    def test_admin_ve_lista_filtros_y_detalle(self, client, admin_user, cliente):
        orden = crear_orden(cliente)
        client.force_login(admin_user)
        assert client.get(LISTA).status_code == 200
        assert client.get(f'{LISTA}?estado=Pendiente&estado_pago=Aprobado').status_code == 200
        assert client.get(f'{LISTA}?q=cliente@test.com').context['cl'].result_count == 1
        assert client.get(f'{LISTA}{orden.pk}/change/').status_code == 200

    def test_no_se_puede_crear_ni_borrar_desde_el_panel(self, client, admin_user, cliente):
        orden = crear_orden(cliente)
        client.force_login(admin_user)
        assert client.get(f'{LISTA}add/').status_code == 403
        assert client.get(f'{LISTA}{orden.pk}/delete/').status_code == 403


class TestEdicion:
    def test_solo_el_codigo_de_rastreo_se_guarda(self, client, admin_user, cliente):
        orden = crear_orden(cliente)
        client.force_login(admin_user)
        client.post(f'{LISTA}{orden.pk}/change/', {
            'codigo_rastreo': 'ABC123', 'estado': 'Entregado', 'estado_pago': 'Aprobado', 'total': '1',
            'items-TOTAL_FORMS': '0', 'items-INITIAL_FORMS': '1', 'items-MIN_NUM_FORMS': '0', 'items-MAX_NUM_FORMS': '1000',
        })
        orden.refresh_from_db()
        assert orden.codigo_rastreo == 'ABC123'
        assert orden.estado == 'Pendiente' and orden.estado_pago == 'Pendiente'
        assert orden.total == Decimal('119800')


class TestAcciones:
    def test_enviar_con_pago_y_rastreo(self, client, admin_user, cliente):
        orden = crear_orden(cliente, estado_pago='Aprobado', codigo_rastreo='GUIA1')
        client.force_login(admin_user)
        r = ejecutar(client, 'marcar_enviadas', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Enviado'
        assert any('1 orden(es) marcada(s) como enviada(s)' in m for m in mensajes(r))

    def test_enviar_sin_pago_aprobado_se_rechaza(self, client, admin_user, cliente):
        orden = crear_orden(cliente, codigo_rastreo='GUIA1')
        client.force_login(admin_user)
        r = ejecutar(client, 'marcar_enviadas', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Pendiente'
        assert any('pago no está aprobado' in m for m in mensajes(r))

    def test_enviar_sin_codigo_se_rechaza(self, client, admin_user, cliente):
        orden = crear_orden(cliente, estado_pago='Aprobado')
        client.force_login(admin_user)
        r = ejecutar(client, 'marcar_enviadas', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Pendiente'
        assert any('código de rastreo' in m for m in mensajes(r))

    def test_entregar_sin_pasar_por_enviado_se_rechaza(self, client, admin_user, cliente):
        orden = crear_orden(cliente, estado_pago='Aprobado', codigo_rastreo='G')
        client.force_login(admin_user)
        r = ejecutar(client, 'marcar_entregadas', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Pendiente'
        assert any('debe pasar por Enviado' in m for m in mensajes(r))

    def test_entregar_una_enviada(self, client, admin_user, cliente):
        orden = crear_orden(cliente, estado='Enviado', estado_pago='Aprobado', codigo_rastreo='G')
        client.force_login(admin_user)
        ejecutar(client, 'marcar_entregadas', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Entregado'

    def test_no_retrocede(self, client, admin_user, cliente):
        orden = crear_orden(cliente, estado='Entregado', estado_pago='Aprobado', codigo_rastreo='G')
        client.force_login(admin_user)
        ejecutar(client, 'marcar_enviadas', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Entregado'

    def test_cancelada_no_cambia(self, client, admin_user, cliente):
        orden = crear_orden(cliente, estado='Cancelado', estado_pago='Aprobado', codigo_rastreo='G')
        client.force_login(admin_user)
        ejecutar(client, 'marcar_enviadas', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Cancelado'

    def test_cancelar_pagada_repone_stock(self, client, admin_user, cliente, variante):
        orden = crear_orden(cliente, estado_pago='Aprobado')
        client.force_login(admin_user)
        ejecutar(client, 'cancelar_ordenes', orden)
        orden.refresh_from_db()
        variante.refresh_from_db()
        assert orden.estado == 'Cancelado'
        assert variante.stock == 7

    def test_cancelar_no_pagada_no_toca_stock(self, client, admin_user, cliente, variante):
        orden = crear_orden(cliente)
        client.force_login(admin_user)
        ejecutar(client, 'cancelar_ordenes', orden)
        variante.refresh_from_db()
        assert variante.stock == 5

    def test_no_se_cancela_una_enviada(self, client, admin_user, cliente):
        orden = crear_orden(cliente, estado='Enviado', estado_pago='Aprobado', codigo_rastreo='G')
        client.force_login(admin_user)
        r = ejecutar(client, 'cancelar_ordenes', orden)
        orden.refresh_from_db()
        assert orden.estado == 'Enviado'
        assert any('No se puede cancelar' in m for m in mensajes(r))

    def test_lote_mixto_aplica_las_validas_y_avisa_de_las_otras(self, client, admin_user, cliente):
        buena = crear_orden(cliente, estado_pago='Aprobado', codigo_rastreo='G1')
        mala = crear_orden(cliente, codigo_rastreo='G2')
        client.force_login(admin_user)
        r = ejecutar(client, 'marcar_enviadas', buena, mala)
        buena.refresh_from_db(); mala.refresh_from_db()
        assert buena.estado == 'Enviado' and mala.estado == 'Pendiente'
        msgs = mensajes(r)
        assert any('1 orden(es)' in m for m in msgs) and any(f'Orden #{mala.pk}' in m for m in msgs)
