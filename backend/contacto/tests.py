import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from contacto.models import MensajeContacto, Suscriptor
from usuarios.models import Usuario

URL_CONTACTO = '/api/contacto/'
URL_NEWSLETTER = '/api/newsletter/'


@pytest.fixture(autouse=True)
def limpiar_limite_de_envios():
    # El throttling guarda los contadores en caché: se limpia entre tests.
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def admin_user(db):
    return Usuario.objects.create_superuser(
        correo='admin@test.com', password='clave12345', nombre='Admin', apellido='Worven',
    )


MENSAJE_VALIDO = {'nombre': 'Laura', 'correo': 'Laura@Correo.com', 'mensaje': '¿Tienen talla XL?'}


# ---------- Contacto ----------

@pytest.mark.django_db
class TestContacto:
    def test_guarda_mensaje_y_confirma(self, api):
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json')
        assert r.status_code == 201
        assert r.data['confirmacion']
        msg = MensajeContacto.objects.get(pk=r.data['id'])
        assert msg.nombre == 'Laura'
        assert msg.correo == 'laura@correo.com'
        assert msg.fecha is not None

    def test_no_requiere_autenticacion_aunque_envie_token_invalido(self, api):
        api.credentials(HTTP_AUTHORIZATION='Bearer token-vencido')
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json')
        assert r.status_code == 201

    @pytest.mark.parametrize('campo', ['nombre', 'correo', 'mensaje'])
    def test_campos_obligatorios(self, api, campo):
        datos = {**MENSAJE_VALIDO}
        del datos[campo]
        r = api.post(URL_CONTACTO, datos, format='json')
        assert r.status_code == 400
        assert campo in r.data
        assert MensajeContacto.objects.count() == 0

    def test_mensaje_solo_espacios_es_invalido(self, api):
        r = api.post(URL_CONTACTO, {**MENSAJE_VALIDO, 'mensaje': '    '}, format='json')
        assert r.status_code == 400

    def test_correo_invalido(self, api):
        r = api.post(URL_CONTACTO, {**MENSAJE_VALIDO, 'correo': 'no-es-correo'}, format='json')
        assert r.status_code == 400
        assert 'correo' in r.data

    def test_limite_de_envios_por_ip(self, api):
        for _ in range(10):
            assert api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json').status_code == 201
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json')
        assert r.status_code == 429

    def test_limite_no_se_salta_cambiando_x_forwarded_for(self, api):
        # Sin proxy delante (NUM_PROXIES=0) la cabecera la puede inventar el cliente:
        # no debe contar como otra IP.
        for i in range(10):
            r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json', HTTP_X_FORWARDED_FOR=f'10.0.0.{i}')
            assert r.status_code == 201
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json', HTTP_X_FORWARDED_FOR='10.0.0.99')
        assert r.status_code == 429

    def test_detras_de_un_proxy_usa_la_ip_que_agrega_el_proxy(self, api, settings):
        # Con NUM_PROXIES=1 cuenta la última IP de X-Forwarded-For, la que agrega
        # el proxy; lo que el cliente ponga antes no cambia su identidad.
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 1}
        for i in range(10):
            r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json',
                         HTTP_X_FORWARDED_FOR=f'1.2.3.{i}, 200.1.1.1')
            assert r.status_code == 201
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json',
                     HTTP_X_FORWARDED_FOR='9.9.9.9, 200.1.1.1')
        assert r.status_code == 429
        # Otro cliente real (otra IP agregada por el proxy) tiene su propio límite
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json',
                     HTTP_X_FORWARDED_FOR='200.2.2.2')
        assert r.status_code == 201

    def test_en_railway_el_limite_es_por_cliente_y_no_por_proxy(self, api, settings):
        # Railway manda "cliente, proxy interno", y el proxy cambia entre peticiones.
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, 'NUM_PROXIES': 2}
        for i in range(10):
            r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json',
                         HTTP_X_FORWARDED_FOR=f'200.1.1.1, 46.0.0.{i % 2}')
            assert r.status_code == 201
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json',
                     HTTP_X_FORWARDED_FOR='200.1.1.1, 46.0.0.1')
        assert r.status_code == 429
        # Otro cliente que pasa por el mismo proxy no queda bloqueado
        r = api.post(URL_CONTACTO, MENSAJE_VALIDO, format='json',
                     HTTP_X_FORWARDED_FOR='200.2.2.2, 46.0.0.1')
        assert r.status_code == 201


# ---------- Newsletter ----------

@pytest.mark.django_db
class TestNewsletter:
    def test_suscribe_correo(self, api):
        r = api.post(URL_NEWSLETTER, {'correo': 'fan@worven.co'}, format='json')
        assert r.status_code == 201
        assert r.data['confirmacion']
        assert Suscriptor.objects.filter(correo='fan@worven.co').exists()

    def test_no_permite_correo_duplicado(self, api):
        api.post(URL_NEWSLETTER, {'correo': 'fan@worven.co'}, format='json')
        r = api.post(URL_NEWSLETTER, {'correo': 'fan@worven.co'}, format='json')
        assert r.status_code == 400
        assert 'ya está suscrito' in r.data['correo'][0]
        assert Suscriptor.objects.count() == 1

    def test_duplicado_ignora_mayusculas_y_espacios(self, api):
        api.post(URL_NEWSLETTER, {'correo': 'fan@worven.co'}, format='json')
        r = api.post(URL_NEWSLETTER, {'correo': '  FAN@Worven.CO '}, format='json')
        assert r.status_code == 400
        assert Suscriptor.objects.count() == 1

    def test_correo_obligatorio_y_valido(self, api):
        assert api.post(URL_NEWSLETTER, {}, format='json').status_code == 400
        assert api.post(URL_NEWSLETTER, {'correo': 'x'}, format='json').status_code == 400


# ---------- Panel de admin ----------

@pytest.mark.django_db
class TestAdmin:
    def test_admin_ve_mensajes_y_suscriptores(self, client, admin_user):
        MensajeContacto.objects.create(nombre='Laura', correo='l@c.com', mensaje='Hola')
        Suscriptor.objects.create(correo='fan@worven.co')
        client.force_login(admin_user)
        r = client.get('/admin/contacto/mensajecontacto/')
        assert r.status_code == 200
        assert 'Laura' in r.content.decode()
        r = client.get('/admin/contacto/suscriptor/')
        assert r.status_code == 200
        assert 'fan@worven.co' in r.content.decode()

    def test_admin_es_solo_lectura(self, client, admin_user):
        msg = MensajeContacto.objects.create(nombre='Laura', correo='l@c.com', mensaje='Hola')
        client.force_login(admin_user)
        assert client.get('/admin/contacto/mensajecontacto/add/').status_code == 403
        assert client.get('/admin/contacto/suscriptor/add/').status_code == 403
        r = client.post(
            f'/admin/contacto/mensajecontacto/{msg.pk}/change/',
            {'nombre': 'Otro', 'correo': 'o@c.com', 'mensaje': 'Cambiado'},
        )
        assert r.status_code == 403
        msg.refresh_from_db()
        assert msg.mensaje == 'Hola'
