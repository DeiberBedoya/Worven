/**
 * formularios.js — Utilidades para mostrar errores de la API en formularios.
 *
 * Convención: cada input tiene `name` igual al campo de la API (correo, nombre...)
 * y el formulario tiene un <p class="formMensaje" role="alert"> para mensajes generales.
 * Nunca se usa innerHTML con datos de la API (ver docs/frontend-api.md).
 */
(function (global) {
    'use strict';

    function limpiarErrores(form) {
        form.querySelectorAll('.campoError').forEach((el) => el.remove());
        form.querySelectorAll('[aria-invalid="true"]').forEach((el) => el.removeAttribute('aria-invalid'));
        mensaje(form, '');
    }

    function mensaje(form, texto, tipo = 'error') {
        const caja = form.querySelector('.formMensaje');
        if (!caja) return;
        caja.textContent = texto;
        caja.dataset.tipo = tipo;
        caja.hidden = !texto;
    }

    function errorEnCampo(form, nombre, texto) {
        const input = form.querySelector(`[name="${nombre}"]`);
        if (!input) return false;
        input.setAttribute('aria-invalid', 'true');
        const p = document.createElement('p');
        p.className = 'campoError';
        p.textContent = texto;
        input.insertAdjacentElement('afterend', p);
        return true;
    }

    /** Muestra un ApiError: errores de campo junto a cada input, el resto arriba. */
    function mostrarErrores(form, err) {
        limpiarErrores(form);
        const data = err && err.data;
        let general = '';
        if (data && typeof data === 'object' && !Array.isArray(data)) {
            Object.entries(data).forEach(([campo, valor]) => {
                const texto = Array.isArray(valor) ? valor.join(' ') : String(valor);
                if (campo === 'detail' || campo === 'non_field_errors' || !errorEnCampo(form, campo, texto)) {
                    general = general || texto;
                }
            });
        }
        if (!general && !form.querySelector('.campoError')) {
            general = (err && err.message) || 'Ocurrió un error. Intenta de nuevo.';
        }
        mensaje(form, general);
        const primero = form.querySelector('[aria-invalid="true"]');
        if (primero) primero.focus();
    }

    /** Deshabilita el botón de envío mientras corre `tarea`. */
    async function conEnvio(form, tarea) {
        const boton = form.querySelector('[type="submit"]');
        const textoOriginal = boton ? boton.textContent : '';
        if (boton) {
            boton.disabled = true;
            boton.textContent = 'Un momento...';
        }
        try {
            return await tarea();
        } finally {
            if (boton) {
                boton.disabled = false;
                boton.textContent = textoOriginal;
            }
        }
    }

    function datosDe(form) {
        const datos = {};
        new FormData(form).forEach((valor, clave) => {
            // Las contraseñas se envían tal cual: un espacio puede ser parte de ellas.
            const esPassword = form.elements[clave] && form.elements[clave].type === 'password';
            datos[clave] = typeof valor === 'string' && !esPassword ? valor.trim() : valor;
        });
        return datos;
    }

    global.formularios = { limpiarErrores, mensaje, mostrarErrores, conEnvio, datosDe };
})(window);
