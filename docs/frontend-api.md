# Integración frontend ↔ API — `frontend/js/api.js`

Capa base en JavaScript (vanilla, `fetch` nativo) que todas las páginas usan para hablar con la API de Django. Ninguna página debería llamar a `fetch` directamente contra el backend.

## Cómo usarla

Incluir el script en la página (antes del script propio de la página):

```html
<script src="js/api.js"></script>
<script src="js/carrito.js"></script>
```

Queda disponible el objeto global `api`:

```js
// Endpoint público: auth: false (no envía token)
const productos = await api.get('/productos/?categoria=hombre&ordering=precio', { auth: false });

// Endpoint autenticado: envía el JWT automáticamente
const carrito = await api.get('/carritos/me/');
await api.post('/carritos/items/', { id_variante: 3, cantidad: 2 });
await api.patch('/carritos/items/7/', { cantidad: 1 });
await api.delete('/carritos/items/7/');
```

| Función | Para qué |
|---|---|
| `api.get / post / put / patch / delete` | Petición a la API. Devuelve el JSON de la respuesta (o `null` si viene vacía). |
| `api.request(ruta, opciones)` | La función base detrás de las anteriores. |
| `api.login(correo, password)` | `POST /auth/login/` y guarda los tokens. |
| `api.registro({nombre, correo, password, ...})` | `POST /auth/registro/` y deja la sesión iniciada. |
| `api.logout({ redirigir })` | Invalida el refresh en el backend (blacklist), borra tokens y redirige (por defecto a `index.html`). |
| `api.estaAutenticado()` | `true` si hay un refresh token vigente. Útil para mostrar "Iniciar sesión" vs "Mi cuenta". |
| `api.usuarioActual()` | Payload del token (p. ej. `user_id`) o `null`. |
| `api.requerirAuth()` | Al inicio de páginas privadas (carrito, checkout, perfil): si no hay sesión, redirige al login. |
| `api.urlSiguiente()` | En la página de login: a dónde volver después de iniciar sesión (lee `?next=`). |

### Opciones de `request`

| Opción | Default | Descripción |
|---|---|---|
| `method` | `'GET'` | |
| `body` | — | Objeto → se envía como JSON. `FormData` → se envía tal cual (subida de imágenes). |
| `auth` | `true` | Enviar `Authorization: Bearer <access>`. Usar `false` en endpoints públicos. |
| `redirigir` | `true` | Si la sesión ya no sirve, ir al login. Con `false` solo se borran los tokens (contador del carrito en páginas públicas). |
| `headers` | `{}` | Headers extra. |
| `signal` | — | `AbortSignal` para cancelar la petición. |

> **¿Por qué `auth: false` en endpoints públicos?** DRF rechaza con 401 un token vencido **aunque el endpoint sea público**. Si el catálogo enviara el token y la sesión ya no se pudiera renovar, el usuario sería sacado al login solo por mirar productos.

### Manejo de errores

Toda respuesta no-2xx lanza un `api.ApiError` con:

- `status`: código HTTP (`0` si no hubo respuesta: servidor apagado, sin internet, CORS).
- `data`: cuerpo de error tal como lo envía DRF, p. ej. `{ correo: ['Ya existe...'] }`.
- `message`: texto listo para mostrar al usuario.

```js
try {
  await api.post('/carritos/items/', { id_variante: 3, cantidad: 99 });
} catch (err) {
  if (err instanceof api.ApiError) {
    mostrarAlerta(err.message);   // "cantidad: No hay stock suficiente"
    console.log(err.status, err.data);
  }
}
```

## Flujo de autenticación y renovación del token

El backend (SimpleJWT) entrega dos tokens: `access` (dura **15 min**) y `refresh` (dura **7 días**).

1. Antes de cada petición autenticada, si al `access` le quedan menos de 30 s, se renueva por adelantado con `POST /api/auth/refresh/`.
2. Si aun así la API responde **401**, se intenta `POST /api/auth/refresh/` y se **reintenta la petición una sola vez** con el access nuevo.
3. Si el refresh también falla (vencido, invalidado por logout, etc.) → se borran los tokens y se **redirige al login** con `?next=<página actual>`.
4. Si varias peticiones reciben 401 al mismo tiempo, comparten **una sola** llamada a refresh.

La página de login se configura en `api.config.loginUrl` (por defecto `login.html`, que se crea en el issue de la pantalla de login).

## Configuración

Por defecto la URL de la API se deduce sola:

- Desarrollo (`localhost` / `127.0.0.1`, Live Server en :5500) → `http://<mismo host>:8000/api`
- Cualquier otro dominio → `/api` (API publicada en el mismo dominio)

Para cambiarla, definir `window.WORVEN_CONFIG` **antes** de cargar `api.js`:

```html
<script>
  window.WORVEN_CONFIG = { apiBaseUrl: 'https://api.worven.co/api', loginUrl: 'login.html' };
</script>
<script src="js/api.js"></script>
```

El backend ya permite CORS desde `http://127.0.0.1:5500` y `http://localhost:5500` (`CORS_ALLOWED_ORIGINS` en `settings.py`). En producción hay que agregar el dominio real ahí.

## Decisión: dónde se guarda el JWT

**Decisión: `localStorage`** (claves `worven.access` y `worven.refresh`).

### Opciones evaluadas

| | `localStorage` | Cookie `HttpOnly` | Solo en memoria (variable JS) |
|---|---|---|---|
| ¿JavaScript puede leer el token? | Sí | No | Sí, pero solo mientras la página está abierta |
| Riesgo ante **XSS** | Alto: un script inyectado puede robar el token y usarlo desde otro lado | Bajo: el script no puede leerlo (aunque sí puede hacer peticiones mientras la página esté abierta) | Medio |
| Riesgo ante **CSRF** | Ninguno: el navegador no envía el token solo | Existe: hay que usar `SameSite` + token CSRF | Ninguno |
| Sobrevive al cambiar de página | Sí | Sí | **No**: este sitio es multipágina, cada navegación lo pierde |
| Cambios en el backend | Ninguno (SimpleJWT ya devuelve los tokens en el JSON) | Vistas propias de login/refresh/logout que pongan/lean cookies, CSRF, y cookies cross-site entre :5500 y :8000 en desarrollo | Ninguno, pero obligaría a guardar el refresh en otro lado igual |

### Por qué `localStorage`

- El frontend es **HTML estático multipágina** servido en un origen distinto al de la API en desarrollo (`:5500` vs `:8000`). Las cookies `HttpOnly` entre orígenes distintos requieren `SameSite=None; Secure` (HTTPS) y manejo de CSRF, lo que complica mucho el entorno local para un MVP.
- La API ya está construida para enviar los tokens en el cuerpo y recibirlos en el header `Authorization: Bearer`, que es el uso estándar de SimpleJWT.
- Guardar el access solo en memoria no sirve en un sitio multipágina: se perdería en cada clic.

### Riesgo aceptado y cómo se mitiga

El riesgo principal es que, si alguien logra ejecutar JavaScript en el sitio (XSS), puede leer los tokens. Mitigaciones:

1. **Access de vida corta (15 min)**: un access robado deja de servir rápido.
2. **Logout con blacklist**: `api.logout()` invalida el refresh en el backend.
3. **No insertar datos del usuario/API con `innerHTML`**: usar `textContent` o crear nodos con `document.createElement`. Esta es la regla más importante para el resto de issues de frontend.
4. **Pocos scripts de terceros**: cada script externo (CDN) puede leer `localStorage`. Mantener la lista mínima.
5. Más adelante, en producción: agregar una **Content-Security-Policy** y considerar `ROTATE_REFRESH_TOKENS` + `BLACKLIST_AFTER_ROTATION` en SimpleJWT (`api.js` ya guarda el refresh nuevo si el backend lo envía).

Si el proyecto crece (dominio propio con HTTPS, API y frontend bajo el mismo sitio), la mejora natural es mover el **refresh** a una cookie `HttpOnly; Secure; SameSite=Strict` y dejar solo el access en memoria. Como todo el manejo de tokens está encapsulado en `api.js`, ese cambio no afectaría a las páginas.
