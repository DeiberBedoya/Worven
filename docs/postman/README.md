# Colección de Postman

Prueba la API completa en orden: registro, catálogo, carrito, orden, pago, envío, cancelación y contacto. Incluye los casos de error y el webhook de Wompi simulado.

| Archivo | Qué es |
|---|---|
| `worven.postman_collection.json` | Las peticiones y sus pruebas |
| `worven-local.postman_environment.json` | Variables para correrla en local, sin contraseñas |
| `wompi_falso.py` | Hace de Wompi en tu computador (solo usa Python, no instala nada) |

> Córrela solo en local. Crea usuarios, productos y órdenes de prueba en la base de datos.

## Por qué hace falta el Wompi falso

El backend no confía en lo que dice el webhook: toma el id de la transacción y la consulta a Wompi. Una transacción inventada no existe en Wompi, así que la orden nunca se aprobaría. `wompi_falso.py` responde esa consulta.

## Preparar

Necesitas el backend instalado (ver `backend/README.md`), con las migraciones aplicadas y un usuario admin (`python manage.py createsuperuser`).

1. En una terminal, desde la raíz del repositorio:

   ```powershell
   python docs/postman/wompi_falso.py
   ```

2. En otra terminal, desde `backend/` y con el entorno virtual activo, arranca la API apuntando al Wompi falso. Estas variables solo valen en esa terminal y no cambian tu `.env`:

   ```powershell
   $env:WOMPI_API_URL = "http://127.0.0.1:9000/v1"
   $env:WOMPI_PUBLIC_KEY = "pub_test_xxxxxxxx"
   $env:WOMPI_PRIVATE_KEY = "prv_test_xxxxxxxx"
   $env:WOMPI_INTEGRITY_SECRET = "test_integrity_xxxxxxxx"
   $env:WOMPI_EVENTS_SECRET = "test_events_xxxxxxxx"
   python manage.py runserver
   ```

3. En Postman: **Import** y elige los dos archivos `.json`.
4. Arriba a la derecha elige el environment **Worven local** y llena `admin_correo` y `admin_password` con tu usuario admin local.

## Correr

En la colección **Worven API**: **Run** → **Run Worven API**. Todas las pruebas deben quedar en verde.

Hay que correrla completa y en orden, porque cada petición usa datos de las anteriores. Los tokens se guardan solos al iniciar sesión.

Las peticiones que terminan en «(error)» comprueban que la API rechace algo: pasan cuando responde con el código de error esperado.

## Si algo falla

| Síntoma | Causa |
|---|---|
| Falla «Login de admin» y después todo lo de admin | Falta `admin_correo` o `admin_password` en el environment |
| `429` en «Contacto y newsletter» | Límite de 10 envíos por hora; cada corrida usa 4. Reinicia el backend |
| `503` en los webhooks | `wompi_falso.py` no está corriendo, o el backend arrancó sin las variables del paso 2 |
| `400` en todos los webhooks | `wompi_events_secret` del environment no es igual a `WOMPI_EVENTS_SECRET` del backend |

## Antes de subir cambios

Si exportas de nuevo el environment, revisa que `admin_password` y los tokens queden vacíos. Las llaves reales de Wompi nunca van en estos archivos.
