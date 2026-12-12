import pytest
from rest_framework.test import APIClient

from productos.models import Producto, VarianteProducto
from usuarios.models import Usuario


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def usuario_cliente(db):
    return Usuario.objects.create_user(
        correo='cliente@test.com',
        password='clave12345',
        nombre='Juan',
        apellido='Pérez',
    )


@pytest.fixture
def usuario_admin(db):
    return Usuario.objects.create_superuser(
        correo='admin@test.com',
        password='clave12345',
        nombre='Admin',
        apellido='Worven',
    )


@pytest.fixture
def producto(db):
    return Producto.objects.create(
        nombre='Camiseta Básica',
        descripcion='Camiseta de algodón',
        precio=59900,
        categoria='camisetas',
    )

def crear_productos(cantidad, categoria='camisetas'):
    productos = []
    for i in range(cantidad):
        productos.append(Producto(
            nombre=f'Camiseta {i}',
            precio=10000 + i,
            categoria=categoria,
        ))
    Producto.objects.bulk_create(productos)


@pytest.mark.django_db
class TestListaProductos:
    def test_paginacion_minimo_12_por_pagina(self, api_client):
        crear_productos(15)
        response = api_client.get('/api/productos/')
        assert response.status_code == 200
        assert len(response.data['results']) == 12
        assert response.data['count'] == 15

    def test_filtro_por_categoria(self, api_client):
        crear_productos(3, categoria='camisetas')
        crear_productos(2, categoria='pantalones')
        response = api_client.get('/api/productos/?categoria=pantalones')
        assert response.status_code == 200
        assert response.data['count'] == 2
        assert all(p['categoria'] == 'pantalones' for p in response.data['results'])

    def test_sin_resultados(self, api_client):
        response = api_client.get('/api/productos/?categoria=inexistente')
        assert response.status_code == 200
        assert response.data['count'] == 0

    def test_producto_inactivo_no_aparece_en_catalogo(self, api_client, producto):
        producto.activo = False
        producto.save()
        response = api_client.get('/api/productos/')
        assert response.data['count'] == 0


@pytest.mark.django_db
class TestDetalleProducto:
    def test_detalle_incluye_variantes(self, api_client, producto):
        VarianteProducto.objects.create(producto=producto, talla='S', color='Blanco', stock=5, sku='CAM-S-BLA')
        response = api_client.get(f'/api/productos/{producto.id}/')
        assert response.status_code == 200
        assert len(response.data['variantes']) == 1


@pytest.mark.django_db
class TestCrearProducto:
    def test_admin_puede_crear(self, api_client, usuario_admin):
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.post('/api/productos/', {
            'nombre': 'Camiseta Nueva',
            'precio': '45000',
            'categoria': 'camisetas',
            'activo': True,
        })
        assert response.status_code == 201
        assert response.data['activo'] is True

    def test_cliente_no_puede_crear(self, api_client, usuario_cliente):
        api_client.force_authenticate(user=usuario_cliente)
        response = api_client.post('/api/productos/', {
            'nombre': 'Camiseta Nueva',
            'precio': '45000',
            'categoria': 'camisetas',
        })
        assert response.status_code == 403

    def test_anonimo_no_puede_crear(self, api_client):
        response = api_client.post('/api/productos/', {
            'nombre': 'Camiseta Nueva',
            'precio': '45000',
            'categoria': 'camisetas',
        })
        assert response.status_code == 401

    def test_precio_en_cero_es_invalido(self, api_client, usuario_admin):
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.post('/api/productos/', {
            'nombre': 'Camiseta Gratis',
            'precio': '0',
            'categoria': 'camisetas',
        })
        assert response.status_code == 400

@pytest.mark.django_db
class TestActualizarProducto:
    def test_admin_puede_editar(self, api_client, usuario_admin, producto):
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.patch(f'/api/productos/{producto.id}/', {'precio': '75000'})
        assert response.status_code == 200
        assert response.data['precio'] == '75000.00'

    def test_cliente_no_puede_editar(self, api_client, usuario_cliente, producto):
        api_client.force_authenticate(user=usuario_cliente)
        response = api_client.patch(f'/api/productos/{producto.id}/', {'precio': '75000'})
        assert response.status_code == 403


@pytest.mark.django_db
class TestDesactivarProducto:
    def test_admin_puede_desactivar(self, api_client, usuario_admin, producto):
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.patch(f'/api/productos/{producto.id}/desactivar/')
        assert response.status_code == 200

        producto.refresh_from_db()
        assert producto.activo is False

    def test_desactivar_no_borra_de_bd(self, api_client, usuario_admin, producto):
        api_client.force_authenticate(user=usuario_admin)
        api_client.patch(f'/api/productos/{producto.id}/desactivar/')
        assert Producto.objects.filter(id=producto.id).exists()

    def test_cliente_no_puede_desactivar(self, api_client, usuario_cliente, producto):
        api_client.force_authenticate(user=usuario_cliente)
        response = api_client.patch(f'/api/productos/{producto.id}/desactivar/')
        assert response.status_code == 403


@pytest.mark.django_db
class TestVariantes:
    def test_admin_puede_agregar_variante(self, api_client, usuario_admin, producto):
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.post(f'/api/productos/{producto.id}/variantes/', {
            'talla': 'L',
            'color': 'Azul',
            'stock': 20,
            'sku': 'CAM-L-AZU',
        })
        assert response.status_code == 201

    def test_no_permite_sku_repetido(self, api_client, usuario_admin, producto):
        VarianteProducto.objects.create(producto=producto, talla='M', color='Negro', stock=10, sku='CAM-M-NEG')
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.post(f'/api/productos/{producto.id}/variantes/', {
            'talla': 'L',
            'color': 'Azul',
            'stock': 20,
            'sku': 'CAM-M-NEG',
        })
        assert response.status_code == 400

    def test_stock_negativo_es_invalido(self, api_client, usuario_admin, producto):
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.post(f'/api/productos/{producto.id}/variantes/', {
            'talla': 'L',
            'color': 'Azul',
            'stock': -5,
            'sku': 'CAM-L-AZU',
        })
        assert response.status_code == 400

    def test_cliente_no_puede_agregar_variante(self, api_client, usuario_cliente, producto):
        api_client.force_authenticate(user=usuario_cliente)
        response = api_client.post(f'/api/productos/{producto.id}/variantes/', {
            'talla': 'L',
            'color': 'Azul',
            'stock': 20,
            'sku': 'CAM-L-AZU',
        })
        assert response.status_code == 403

    def test_admin_puede_editar_variante(self, api_client, usuario_admin, producto):
        variante = VarianteProducto.objects.create(
            producto=producto, talla='M', color='Negro', stock=10, sku='CAM-M-NEG',
        )
        api_client.force_authenticate(user=usuario_admin)
        response = api_client.patch(f'/api/productos/variantes/{variante.id}/', {'stock': 3})
        assert response.status_code == 200
        variante.refresh_from_db()
        assert variante.stock == 3

@pytest.mark.django_db
class TestOrdenamientoCatalogo:
    def _crear(self):
        # Se crean en este orden: Barata (mas antigua), Media, Cara (mas reciente).
        barata = Producto.objects.create(nombre='Barata', precio=10000, categoria='camisetas')
        media = Producto.objects.create(nombre='Media', precio=50000, categoria='camisetas')
        cara = Producto.objects.create(nombre='Cara', precio=90000, categoria='camisetas')
        return barata, media, cara

    def _nombres(self, api_client, query=''):
        response = api_client.get(f'/api/productos/{query}')
        assert response.status_code == 200
        return [p['nombre'] for p in response.data['results']]

    def test_precio_de_menor_a_mayor(self, api_client):
        self._crear()
        assert self._nombres(api_client, '?ordering=precio') == ['Barata', 'Media', 'Cara']

    def test_precio_de_mayor_a_menor(self, api_client):
        self._crear()
        assert self._nombres(api_client, '?ordering=-precio') == ['Cara', 'Media', 'Barata']

    def test_fecha_lanzamiento_mas_reciente_primero(self, api_client):
        self._crear()
        assert self._nombres(api_client, '?ordering=-fecha_creacion') == ['Cara', 'Media', 'Barata']

    def test_sin_parametro_ordena_por_lanzamiento_reciente(self, api_client):
        self._crear()
        assert self._nombres(api_client) == ['Cara', 'Media', 'Barata']

    def test_fecha_mas_antigua_primero(self, api_client):
        self._crear()
        assert self._nombres(api_client, '?ordering=fecha_creacion') == ['Barata', 'Media', 'Cara']

    def test_ordenamiento_se_combina_con_filtro_de_categoria(self, api_client):
        self._crear()
        Producto.objects.create(nombre='Pantalon', precio=5000, categoria='pantalones')
        assert self._nombres(api_client, '?categoria=camisetas&ordering=-precio') == ['Cara', 'Media', 'Barata']

    def test_campo_no_permitido_se_ignora_y_usa_el_orden_por_defecto(self, api_client):
        self._crear()
        response = api_client.get('/api/productos/?ordering=nombre')
        assert response.status_code == 200
        assert [p['nombre'] for p in response.data['results']] == ['Cara', 'Media', 'Barata']

    def test_el_orden_se_mantiene_entre_paginas(self, api_client):
        crear_productos(15)  # precios 10000..10014
        pagina1 = api_client.get('/api/productos/?ordering=precio').data['results']
        pagina2 = api_client.get('/api/productos/?ordering=precio&page=2').data['results']
        precios = [float(p['precio']) for p in pagina1 + pagina2]
        assert precios == sorted(precios)
        assert len(precios) == 15

    def test_precios_iguales_no_repiten_ni_pierden_productos_al_paginar(self, api_client):
        for i in range(15):
            Producto.objects.create(nombre=f'Igual {i}', precio=20000, categoria='camisetas')
        ids = []
        for pagina in (1, 2):
            ids += [p['id_producto'] if 'id_producto' in p else p['id']
                    for p in api_client.get(f'/api/productos/?ordering=precio&page={pagina}').data['results']]
        assert len(ids) == 15 and len(set(ids)) == 15
