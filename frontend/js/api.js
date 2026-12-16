/**
 * api.js — Capa base de comunicación entre el frontend y la API de Worven.
 *
 * Todas las páginas deben hablar con el backend a través de este archivo, en
 * vez de usar `fetch` directamente. Así la URL base, los headers, el JWT, la
 * renovación del token y el manejo de errores viven en un solo lugar.
 *
 * Uso en una página:
 *
 *   <script src="js/api.js"></script>
 *   <script>
 *     // Público (no envía token)
 *     const productos = await api.get('/productos/?ordering=precio', { auth: false });
 *
 *     // Autenticado (envía el token; si expiró lo renueva solo)
 *     const carrito = await api.get('/carritos/me/');
 *     await api.post('/carritos/items/', { id_variante: 3, cantidad: 1 });
 *   </script>
 *
 * Documentación completa y decisión sobre dónde se guarda el JWT:
 * docs/frontend-api.md
 */
(function (global) {
    'use strict';

    // ------------------------------------------------------------------
    // Configuración
    // ------------------------------------------------------------------
    // Se puede sobrescribir definiendo `window.WORVEN_CONFIG` ANTES de
    // cargar este archivo, por ejemplo:
    //   <script>window.WORVEN_CONFIG = { apiBaseUrl: 'https://api.worven.co/api' };</script>

    function urlBasePorDefecto() {
        const { protocol, hostname } = global.location;
        // En desarrollo el frontend corre en Live Server (:5500) y Django en :8000.
        if (hostname === 'localhost' || hostname === '127.0.0.1') {
            return `${protocol}//${hostname}:8000/api`;
        }
        // En producción se asume que la API está publicada en el mismo dominio.
        return '/api';
    }

    const configUsuario = global.WORVEN_CONFIG || {};

    const CONFIG = {
        apiBaseUrl: (configUsuario.apiBaseUrl || urlBasePorDefecto()).replace(/\/+$/, ''),
        loginUrl: configUsuario.loginUrl || 'login.html',
        // Si al access le quedan menos de estos segundos, se renueva antes de
        // enviar la petición (evita un 401 + reintento innecesario).
        margenRenovacionSeg: 30,
    };

    const CLAVE_ACCESS = 'worven.access';
    const CLAVE_REFRESH = 'worven.refresh';

    const RUTA_LOGIN = '/auth/login/';
    const RUTA_REFRESH = '/auth/refresh/';
    const RUTA_LOGOUT = '/auth/logout/';
    const RUTA_REGISTRO = '/auth/registro/';

    // ------------------------------------------------------------------
    // Errores
    // ------------------------------------------------------------------

    /**
     * Error lanzado por cualquier petición que no responda 2xx.
     *  - status: código HTTP (0 si no hubo respuesta, p. ej. servidor caído).
     *  - data:   cuerpo de la respuesta tal como lo envía DRF
     *            (p. ej. { correo: ['Este campo es requerido.'] }).
     */
    class ApiError extends Error {
        constructor(status, data, mensaje) {
            super(mensaje || mensajeDesdeRespuesta(status, data));
            this.name = 'ApiError';
            this.status = status;
            this.data = data;
        }
    }

    // Convierte el cuerpo de error de DRF en un texto legible para mostrar al usuario.
    function mensajeDesdeRespuesta(status, data) {
        if (data && typeof data === 'object') {
            if (typeof data.detail === 'string') return data.detail;
            const primerCampo = Object.keys(data)[0];
            if (primerCampo) {
                const valor = data[primerCampo];
                const texto = Array.isArray(valor) ? valor[0] : valor;
                if (typeof texto === 'string') {
                    return primerCampo === 'non_field_errors' ? texto : `${primerCampo}: ${texto}`;
                }
            }
        }
        if (typeof data === 'string' && data) return data;
        if (status === 0) return 'No se pudo conectar con el servidor. Intenta de nuevo.';
        if (status >= 500) return 'Ocurrió un error en el servidor. Intenta más tarde.';
        return `Error ${status}`;
    }

    // ------------------------------------------------------------------
    // Almacenamiento de tokens (ver docs/frontend-api.md para el trade-off)
    // ------------------------------------------------------------------

    const tokens = {
        get access() { return global.localStorage.getItem(CLAVE_ACCESS); },
        get refresh() { return global.localStorage.getItem(CLAVE_REFRESH); },
        guardar({ access, refresh }) {
            if (access) global.localStorage.setItem(CLAVE_ACCESS, access);
            if (refresh) global.localStorage.setItem(CLAVE_REFRESH, refresh);
        },
        borrar() {
            global.localStorage.removeItem(CLAVE_ACCESS);
            global.localStorage.removeItem(CLAVE_REFRESH);
        },
    };

    // Lee el payload de un JWT (sin verificar la firma: eso lo hace el backend).
    function leerPayload(token) {
        try {
            const base64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
            const json = decodeURIComponent(
                atob(base64)
                    .split('')
                    .map((c) => '%' + c.charCodeAt(0).toString(16).padStart(2, '0'))
                    .join('')
            );
            return JSON.parse(json);
        } catch (e) {
            return null;
        }
    }

    // true si el token no existe, no se puede leer o vence en menos de `margenSeg`.
    function tokenVencido(token, margenSeg = 0) {
        if (!token) return true;
        const payload = leerPayload(token);
        if (!payload || typeof payload.exp !== 'number') return true;
        return payload.exp * 1000 <= Date.now() + margenSeg * 1000;
    }

    // ------------------------------------------------------------------
    // Sesión
    // ------------------------------------------------------------------

    /**
     * ¿Hay una sesión utilizable? Se considera autenticado mientras el refresh
     * token siga vigente, porque con él se puede obtener un access nuevo.
     * Es una comprobación local: el backend sigue teniendo la última palabra
     * (p. ej. si el refresh fue invalidado por logout en otro dispositivo).
     */
    function estaAutenticado() {
        return !tokenVencido(tokens.refresh);
    }

    // Datos básicos del usuario guardados en el access token (p. ej. user_id).
    function usuarioActual() {
        return estaAutenticado() ? leerPayload(tokens.access || tokens.refresh) : null;
    }

    function enPaginaLogin() {
        const login = new URL(CONFIG.loginUrl, global.location.href);
        return global.location.pathname === login.pathname;
    }

    /** Envía al usuario al login, recordando a qué página volver después. */
    function redirigirALogin() {
        if (enPaginaLogin()) return;
        const destino = new URL(CONFIG.loginUrl, global.location.href);
        destino.searchParams.set('next', global.location.pathname + global.location.search);
        global.location.assign(destino.toString());
    }

    /**
     * Para páginas que solo puede ver un usuario con sesión (carrito, checkout,
     * perfil...). Llamarla al inicio del script de la página:
     *   api.requerirAuth();
     */
    function requerirAuth() {
        if (!estaAutenticado()) {
            tokens.borrar();
            redirigirALogin();
            return false;
        }
        return true;
    }

    // Si hay varias peticiones con 401 al mismo tiempo, todas esperan la misma
    // renovación en vez de lanzar un POST /auth/refresh/ cada una.
    let renovacionEnCurso = null;

    /**
     * Pide un access nuevo usando el refresh. Devuelve true si lo consiguió.
     * Nunca lanza error: si falla, devuelve false.
     */
    function renovarAccess() {
        if (renovacionEnCurso) return renovacionEnCurso;

        const refresh = tokens.refresh;
        if (tokenVencido(refresh)) return Promise.resolve(false);

        renovacionEnCurso = fetch(CONFIG.apiBaseUrl + RUTA_REFRESH, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({ refresh }),
        })
            .then(async (resp) => {
                if (!resp.ok) return false;
                const data = await resp.json();
                // Si el backend activa ROTATE_REFRESH_TOKENS también llega un refresh nuevo.
                tokens.guardar({ access: data.access, refresh: data.refresh });
                return Boolean(data.access);
            })
            .catch(() => false)
            .finally(() => {
                renovacionEnCurso = null;
            });

        return renovacionEnCurso;
    }

    /** La sesión ya no es válida: limpia los tokens y manda al login. */
    function forzarLogout() {
        tokens.borrar();
        redirigirALogin();
    }

    // ------------------------------------------------------------------
    // Petición base
    // ------------------------------------------------------------------

    function construirUrl(ruta) {
        if (/^https?:\/\//i.test(ruta)) return ruta;
        return CONFIG.apiBaseUrl + (ruta.startsWith('/') ? ruta : '/' + ruta);
    }

    async function leerCuerpo(resp) {
        if (resp.status === 204 || resp.status === 205) return null;
        const texto = await resp.text();
        if (!texto) return null;
        const tipo = resp.headers.get('Content-Type') || '';
        if (tipo.includes('application/json')) {
            try { return JSON.parse(texto); } catch (e) { return texto; }
        }
        return texto;
    }

    /**
     * Hace una petición a la API.
     *
     * @param {string} ruta     Ruta relativa a la URL base, p. ej. '/carritos/me/'.
     * @param {object} [opciones]
     * @param {string} [opciones.method='GET']
     * @param {*}      [opciones.body]     Objeto (se envía como JSON) o FormData (p. ej. imágenes).
     * @param {boolean}[opciones.auth=true] Enviar el JWT. Usar `false` en endpoints públicos
     *                                      (catálogo, contacto, newsletter) para que un token
     *                                      vencido nunca saque al usuario al login.
     * @param {boolean}[opciones.redirigir=true] Ir al login si la sesión ya no sirve.
     * @param {object} [opciones.headers]  Headers extra.
     * @param {AbortSignal} [opciones.signal]
     * @returns {Promise<*>} El JSON de la respuesta (o null si viene vacía).
     * @throws {ApiError}
     */
    async function request(ruta, opciones = {}) {
        const { method = 'GET', body, auth = true, redirigir = true, headers = {}, signal } = opciones;
        const cerrarSesion = redirigir ? forzarLogout : () => tokens.borrar();

        // Renovación preventiva: si el access está por vencer, se renueva antes.
        if (auth && tokens.refresh && tokenVencido(tokens.access, CONFIG.margenRenovacionSeg)) {
            await renovarAccess();
        }

        const enviar = () => {
            const h = { Accept: 'application/json', ...headers };
            let cuerpo = body;
            if (body !== undefined && body !== null && !(body instanceof FormData)) {
                h['Content-Type'] = 'application/json';
                cuerpo = JSON.stringify(body);
            }
            if (auth && tokens.access) {
                h.Authorization = `Bearer ${tokens.access}`;
            }
            return fetch(construirUrl(ruta), { method, headers: h, body: cuerpo, signal });
        };

        let resp;
        try {
            resp = await enviar();

            // 401 en una petición autenticada: intentar renovar y reintentar UNA vez.
            if (resp.status === 401 && auth) {
                const renovado = await renovarAccess();
                if (!renovado) {
                    cerrarSesion();
                    throw new ApiError(401, await leerCuerpo(resp), 'Tu sesión expiró. Inicia sesión de nuevo.');
                }
                resp = await enviar();
                if (resp.status === 401) {
                    cerrarSesion();
                    throw new ApiError(401, await leerCuerpo(resp), 'Tu sesión expiró. Inicia sesión de nuevo.');
                }
            }
        } catch (err) {
            if (err instanceof ApiError) throw err;
            if (err && err.name === 'AbortError') throw err;
            throw new ApiError(0, null); // red caída, CORS, servidor apagado...
        }

        const data = await leerCuerpo(resp);
        if (!resp.ok) throw new ApiError(resp.status, data);
        return data;
    }

    // ------------------------------------------------------------------
    // Auth
    // ------------------------------------------------------------------

    /** Inicia sesión y guarda los tokens. Lanza ApiError(401) si las credenciales son inválidas. */
    async function login(correo, password) {
        const data = await request(RUTA_LOGIN, {
            method: 'POST',
            body: { correo, password },
            auth: false,
        });
        tokens.guardar(data);
        return data;
    }

    /** Crea la cuenta y deja al usuario con sesión iniciada. */
    async function registro(datos) {
        const data = await request(RUTA_REGISTRO, { method: 'POST', body: datos, auth: false });
        tokens.guardar(data);
        return data;
    }

    /**
     * Cierra sesión: invalida el refresh en el backend (blacklist), borra los
     * tokens locales y redirige. Aunque el backend falle, la sesión local se cierra.
     *   await api.logout();                 // va a index.html
     *   await api.logout({ redirigir: 'login.html' });
     *   await api.logout({ redirigir: false }); // no navega
     */
    async function logout({ redirigir = 'index.html' } = {}) {
        const refresh = tokens.refresh;
        if (refresh) {
            try {
                await request(RUTA_LOGOUT, { method: 'POST', body: { refresh } });
            } catch (e) {
                // Ignorado: lo importante es limpiar la sesión local.
            }
        }
        tokens.borrar();
        if (redirigir) global.location.assign(redirigir);
    }

    /**
     * Para la página de login: a dónde volver tras iniciar sesión.
     * Solo acepta rutas del mismo sitio (evita redirecciones abiertas).
     */
    function urlSiguiente(porDefecto = 'index.html') {
        const next = new URLSearchParams(global.location.search).get('next');
        if (next) {
            // Se valida el origen ya resuelto, no el texto: "/\evil.com" o
            // "//evil.com" parecen rutas locales pero el navegador los lleva a otro sitio.
            try {
                const destino = new URL(next, global.location.origin);
                if (destino.origin === global.location.origin) {
                    // URL absoluta, no solo el pathname: con "/.//evil.com" el origen
                    // coincide pero el pathname queda "//evil.com" y saldría del sitio.
                    return destino.href;
                }
            } catch (e) {
                // next inválido: se ignora
            }
        }
        return porDefecto;
    }

    // ------------------------------------------------------------------
    // API pública
    // ------------------------------------------------------------------

    global.api = {
        config: CONFIG,
        ApiError,

        request,
        get: (ruta, opciones) => request(ruta, { ...opciones, method: 'GET' }),
        post: (ruta, body, opciones) => request(ruta, { ...opciones, method: 'POST', body }),
        put: (ruta, body, opciones) => request(ruta, { ...opciones, method: 'PUT', body }),
        patch: (ruta, body, opciones) => request(ruta, { ...opciones, method: 'PATCH', body }),
        delete: (ruta, opciones) => request(ruta, { ...opciones, method: 'DELETE' }),

        login,
        registro,
        logout,
        estaAutenticado,
        usuarioActual,
        requerirAuth,
        redirigirALogin,
        urlSiguiente,
    };
})(window);
