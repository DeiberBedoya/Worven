/**
 * sesion.js — Comportamiento de sesión común a todas las páginas.
 * Requiere js/api.js cargado antes.
 *
 * - El ícono de usuario del header lleva a "Mi cuenta" si hay sesión, o al login si no.
 */
(function () {
    'use strict';

    function actualizarHeader() {
        const autenticado = api.estaAutenticado();
        document.querySelectorAll('.accountBtn').forEach((boton) => {
            const enlace = boton.closest('a');
            if (!enlace) return;
            enlace.href = autenticado ? 'perfil.html' : 'login.html';
            const etiqueta = autenticado ? 'Mi cuenta' : 'Iniciar sesión';
            boton.setAttribute('aria-label', etiqueta);
            boton.title = etiqueta;
        });
    }

    document.addEventListener('DOMContentLoaded', actualizarHeader);
    // Si se inicia o cierra sesión en otra pestaña, el header se actualiza aquí también.
    window.addEventListener('storage', (e) => {
        if (e.key && e.key.startsWith('worven.')) actualizarHeader();
    });
})();
