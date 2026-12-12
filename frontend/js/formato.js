/** formato.js — Formatos de moneda y fecha en español de Colombia. */
(function (global) {
    'use strict';

    const pesos = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 });
    const fecha = new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium', timeStyle: 'short' });

    global.formato = {
        pesos: (valor) => pesos.format(Number(valor) || 0),
        fecha: (iso) => (iso ? fecha.format(new Date(iso)) : ''),
        /** Crea un elemento con clase y texto (sin innerHTML). */
        el(etiqueta, clase, texto) {
            const nodo = document.createElement(etiqueta);
            if (clase) nodo.className = clase;
            if (texto !== undefined && texto !== null) nodo.textContent = texto;
            return nodo;
        },
    };
})(window);
