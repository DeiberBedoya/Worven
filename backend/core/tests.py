import pytest

from productos.models import Producto
from usuarios.models import Usuario


@pytest.fixture
def admin_user(db):
    return Usuario.objects.create_superuser(
        correo='admin@test.com', password='clave12345', nombre='Admin', apellido='Worven',
    )


@pytest.fixture
def cliente(db):
    return Usuario.objects.create_user(
        correo='cliente@test.com', password='clave12345', nombre='Juan', apellido='Pérez',
    )


@pytest.fixture
def cliente_con_staff(db):
    """Cliente con is_staff=True: aun asi no debe entrar al panel."""
    return Usuario.objects.create_user(
        correo='staff@test.com', password='clave12345', nombre='Sara', apellido='Gómez', is_staff=True,
    )


class TestAccesoAlPanel:
    def test_anonimo_es_enviado_al_login(self, client):
        r = client.get('/admin/')
        assert r.status_code == 302
        assert '/admin/login/' in r['Location']

    def test_cliente_no_accede(self, client, cliente):
        client.force_login(cliente)
        r = client.get('/admin/')
        assert r.status_code == 302
        assert '/admin/login/' in r['Location']

    def test_cliente_con_is_staff_tampoco_accede(self, client, cliente_con_staff):
        client.force_login(cliente_con_staff)
        assert client.get('/admin/').status_code == 302
        assert client.get('/admin/productos/producto/').status_code == 302

    def test_cliente_no_puede_ver_usuarios(self, client, cliente):
        client.force_login(cliente)
        assert client.get('/admin/usuarios/usuario/').status_code == 302

    def test_admin_accede(self, client, admin_user):
        client.force_login(admin_user)
        assert client.get('/admin/').status_code == 200

    def test_admin_inactivo_no_accede(self, client, admin_user):
        admin_user.is_active = False
        admin_user.save()
        client.force_login(admin_user)
        assert client.get('/admin/').status_code == 302

    def test_cliente_no_puede_iniciar_sesion_en_el_login_del_admin(self, client, cliente):
        r = client.post('/admin/login/?next=/admin/', {
            'username': 'cliente@test.com', 'password': 'clave12345',
        })
        assert r.status_code == 200  # vuelve al formulario con error
        assert client.get('/admin/').status_code == 302


class TestUsuariosEnElPanel:
    def test_lista_de_usuarios_registrados(self, client, admin_user, cliente):
        client.force_login(admin_user)
        r = client.get('/admin/usuarios/usuario/')
        assert r.status_code == 200
        assert 'cliente@test.com' in r.content.decode()

    def test_filtro_por_rol_y_busqueda(self, client, admin_user, cliente):
        client.force_login(admin_user)
        r = client.get('/admin/usuarios/usuario/?rol=cliente&q=Juan')
        assert r.status_code == 200
        # El correo del admin tambien sale en la barra superior: se comprueba la lista real.
        assert [u.correo for u in r.context['cl'].result_list] == ['cliente@test.com']

    def test_crear_usuario_desde_el_panel_guarda_la_clave_cifrada(self, client, admin_user):
        client.force_login(admin_user)
        r = client.post('/admin/usuarios/usuario/add/', {
            'correo': 'nuevo@test.com', 'nombre': 'Nuevo', 'apellido': 'Cliente', 'rol': 'cliente',
            'usable_password': 'true', 'password1': 'UnaClaveSegura-2026', 'password2': 'UnaClaveSegura-2026',
        })
        assert r.status_code == 302, r.content.decode()[:500]
        nuevo = Usuario.objects.get(correo='nuevo@test.com')
        assert nuevo.password != 'UnaClaveSegura-2026'
        assert nuevo.check_password('UnaClaveSegura-2026')


class TestProductosEnElPanel:
    def _crear(self):
        Producto.objects.create(nombre='Camiseta A', precio=10000, categoria='camisetas')
        Producto.objects.create(nombre='Pantalón B', precio=20000, categoria='pantalones', activo=False)

    def test_lista_con_busqueda_y_filtros(self, client, admin_user):
        self._crear()
        client.force_login(admin_user)
        assert client.get('/admin/productos/producto/').status_code == 200
        html = client.get('/admin/productos/producto/?categoria=camisetas').content.decode()
        assert 'Camiseta A' in html and 'Pantalón B' not in html
        html = client.get('/admin/productos/producto/?activo__exact=0').content.decode()
        assert 'Pantalón B' in html and 'Camiseta A' not in html
        assert 'Camiseta A' in client.get('/admin/productos/producto/?q=camiseta').content.decode()

    def test_admin_puede_crear_producto(self, client, admin_user):
        client.force_login(admin_user)
        r = client.post('/admin/productos/producto/add/', {
            'nombre': 'Hoodie', 'descripcion': '', 'precio': '120000', 'categoria': 'hoodies', 'activo': 'on',
            'variantes-TOTAL_FORMS': '0', 'variantes-INITIAL_FORMS': '0',
            'variantes-MIN_NUM_FORMS': '0', 'variantes-MAX_NUM_FORMS': '1000',
        })
        assert r.status_code == 302, r.content.decode()[:500]
        assert Producto.objects.filter(nombre='Hoodie').exists()

    def test_accion_desactivar_no_borra_los_productos(self, client, admin_user):
        self._crear()
        activo = Producto.objects.get(nombre='Camiseta A')
        client.force_login(admin_user)
        r = client.post('/admin/productos/producto/', {
            'action': 'desactivar_productos', '_selected_action': [activo.id],
        })
        assert r.status_code == 302
        activo.refresh_from_db()
        assert activo.activo is False
        assert Producto.objects.count() == 2

    def test_accion_activar(self, client, admin_user):
        self._crear()
        inactivo = Producto.objects.get(nombre='Pantalón B')
        client.force_login(admin_user)
        client.post('/admin/productos/producto/', {
            'action': 'activar_productos', '_selected_action': [inactivo.id],
        })
        inactivo.refresh_from_db()
        assert inactivo.activo is True
