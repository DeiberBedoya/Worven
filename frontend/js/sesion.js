/**
 * sesion.js — Comportamiento de sesión común a todas las páginas.
 * Requiere js/api.js cargado antes.
 *
 * - El ícono de usuario del header lleva a "Mi cuenta" si hay sesión, o al login si no.
 * - El ícono del carrito muestra cuántas unidades hay (sesion.actualizarCarrito()).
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

    function pintarContador(cantidad) {
        document.querySelectorAll('.cartBtn').forEach((boton) => {
            let contador = boton.querySelector('.cartContador');
            if (!contador) {
                contador = document.createElement('span');
                contador.className = 'cartContador';
                boton.append(contador);
            }
            contador.textContent = cantidad > 99 ? '99+' : String(cantidad);
            contador.hidden = !cantidad;
            boton.setAttribute('aria-label', cantidad ? `Carrito de compras (${cantidad})` : 'Carrito de compras');
        });
    }

    /** Sin argumento consulta el carrito; con un número solo lo pinta. */
    async function actualizarCarrito(cantidad) {
        if (!api.estaAutenticado()) return pintarContador(0);
        if (typeof cantidad === 'number') return pintarContador(cantidad);
        try {
            // Sin redirigir: un token inválido no debe sacar de una página pública.
            const carrito = await api.get('/carritos/me/', { redirigir: false });
            pintarContador(carrito.cantidad_items);
        } catch (e) {
            pintarContador(0);
        }
    }

    window.sesion = { actualizarCarrito };

    document.addEventListener('DOMContentLoaded', () => {
        actualizarHeader();
        actualizarCarrito();
    });
    // Si se inicia o cierra sesión en otra pestaña, el header se actualiza aquí también.
    window.addEventListener('storage', (e) => {
        if (e.key && e.key.startsWith('worven.')) {
            actualizarHeader();
            actualizarCarrito();
        }
    });
})();
