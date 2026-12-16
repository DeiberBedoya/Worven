# Despliegue en Railway

Guía para publicar Worven (API Django + frontend estático + PostgreSQL) en [Railway](https://railway.com).

## Cómo queda armado

Un solo servicio sirve todo desde el mismo dominio:

| Ruta | Qué sirve |
|---|---|
| `/`, `/login.html`, `/css/...` | Frontend (`frontend/`), servido por WhiteNoise |
| `/api/...` | API REST (Django + DRF) |
| `/admin/` | Panel de administración (jazzmin) |
| `/static/...` | Estáticos del admin (`collectstatic`) |
| `/media/...` | Imágenes de productos (Volume de Railway, si `SERVE_MEDIA=True`) |

Al estar en el mismo dominio, `frontend/js/api.js` usa `/api` directamente y **no hace falta CORS**
(en local sigue usando `http://127.0.0.1:8000/api` desde Live Server).

Archivos de despliegue:

- `railway.json`: builder Railpack y comando de arranque.
- `requirements.txt` (raíz): vacío a propósito, solo para que Railpack detecte Python; las dependencias de `backend/requirements.txt` se instalan en el `buildCommand`.
- `.python-version`: versión de Python (3.13).
- `backend/start.sh`: `migrate` → `createcachetable` → `collectstatic` → `gunicorn`. La caché va en la base de datos para que todos los procesos de gunicorn compartan el límite de envíos.

## Paso a paso

1. **Crear el proyecto**: en Railway, *New Project → Deploy from GitHub repo → DeiberBedoya/Worven*.
   En *Settings → Source* elegir la rama a desplegar (`main` cuando se haga el release, o `develop` para pruebas).
   **No** cambiar el *Root Directory*: el servicio necesita la carpeta `frontend/` además de `backend/`.
2. **Agregar PostgreSQL**: *New → Database → PostgreSQL*.
3. **Generar el dominio**: en el servicio web, *Settings → Networking → Generate Domain*
   (queda algo como `worven-production.up.railway.app`).
4. **Variables del servicio web** (*Variables*):

   | Variable | Valor |
   |---|---|
   | `SECRET_KEY` | una nueva y larga (`python -c "import secrets; print(secrets.token_urlsafe(50))"`), nunca la de desarrollo |
   | `DEBUG` | `False` |
   | `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (referencia al plugin) |
   | `ALLOWED_HOSTS` | `worven-production.up.railway.app` |
   | `CSRF_TRUSTED_ORIGINS` | `https://worven-production.up.railway.app` |
   | `CORS_ALLOWED_ORIGINS` | vacío (mismo dominio) |
   | `NUM_PROXIES` | `2` (Railway manda `X-Forwarded-For` como `cliente, proxy interno`; con `1` se contaría el proxy y todos los visitantes compartirían el límite de contacto/newsletter) |
   | `WOMPI_PUBLIC_KEY`, `WOMPI_PRIVATE_KEY`, `WOMPI_EVENTS_SECRET`, `WOMPI_INTEGRITY_SECRET` | llaves **sandbox** del panel de Wompi |
   | `WOMPI_REDIRECT_URL` | `https://worven-production.up.railway.app/pago-resultado.html` |
   | `PAGO_DEMO` | `True` solo para mostrar la compra sin llaves de Wompi: no se cobra nada y cualquier usuario registrado puede aprobar sus propios pedidos. Necesita `WOMPI_REDIRECT_URL` y se ignora si hay alguna llave de Wompi |

5. **Imágenes de productos** (opcional pero recomendado): el disco del contenedor se borra en cada
   despliegue. Crear un *Volume* montado en `/data` y agregar `MEDIA_ROOT=/data/media` y `SERVE_MEDIA=True`.
6. **Desplegar**. En los logs deben verse las migraciones, `collectstatic` y `Booting worker`.
7. **Crear el administrador** desde tu computador, contra la base de Railway. La `DATABASE_URL` del
   servicio apunta a la red interna (`*.railway.internal`), que no resuelve fuera de Railway: copia
   `DATABASE_PUBLIC_URL` del servicio de PostgreSQL (*Variables*) y, con el backend instalado en local:

   ```powershell
   cd backend
   $env:DATABASE_URL = "<DATABASE_PUBLIC_URL>"
   python manage.py createsuperuser
   Remove-Item Env:DATABASE_URL
   ```

   El usuario queda con `rol=admin`. No guardes esa URL en el repositorio: incluye la contraseña de la base.
8. **Wompi**: en el panel de Wompi (sandbox) → *Desarrolladores → URL de eventos*:
   `https://worven-production.up.railway.app/api/webhooks/wompi/`.

## Verificación

- [ ] `https://<dominio>/` abre la tienda y `http://` redirige a `https://`.
- [ ] Registro e inicio de sesión funcionan.
- [ ] `/admin/` carga con estilos y solo deja entrar a usuarios con `rol=admin`.
- [ ] `/api/docs/` muestra Swagger.
- [ ] El límite de contacto no se salta cambiando `X-Forwarded-For`: 11 envíos seguidos a `/api/contacto/` con valores distintos en esa cabecera → el 11.º responde `429`. En la tabla `django_cache` la clave `throttle_formularios_publicos_<IP>` debe tener tu IP pública, no una de Railway.
- [ ] Compra con [tarjeta de prueba de Wompi](https://docs.wompi.co/docs/colombia/datos-de-prueba-en-sandbox/)
      (`4242 4242 4242 4242` aprobada): el webhook llega (logs) y el pedido queda *Aprobado* y descuenta stock.

## Seguridad en producción

Con `DEBUG=False`, `settings.py` activa: redirección a HTTPS (detrás del proxy de Railway vía
`X-Forwarded-Proto`), cookies de sesión y CSRF solo por HTTPS y HSTS (1 hora por defecto;
subir `SECURE_HSTS_SECONDS` a `31536000` cuando el dominio sea definitivo).
`manage.py check --deploy` solo avisa de `SECURE_HSTS_INCLUDE_SUBDOMAINS` y `SECURE_HSTS_PRELOAD`,
que no aplican a un subdominio de `railway.app`.

Ninguna llave va en el repositorio: todas son variables de Railway.

## Probar la configuración de producción en local

```powershell
cd backend
$env:DEBUG="False"; $env:SECRET_KEY="prueba-local-larga-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"; $env:ALLOWED_HOSTS="127.0.0.1"; $env:SECURE_SSL_REDIRECT="False"
python manage.py check --deploy
python manage.py collectstatic --noinput
python manage.py runserver
```

`gunicorn` no corre en Windows; en local se usa `runserver` (WhiteNoise sirve igual el frontend en `http://127.0.0.1:8000/`).
