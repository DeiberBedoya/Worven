/**
 * carrito.js — Ver, modificar y vaciar items del carrito del usuario.
 * Después de cada cambio se vuelve a pedir el carrito: el total lo calcula el backend.
 */
(function () {
    'use strict';

    if (!api.requerirAuth()) return;

    document.addEventListener('DOMContentLoaded', () => {
        const caja = document.getElementById('carrito');
        const cargando = document.getElementById('carritoCargando');
        const vacio = document.getElementById('carritoVacio');
        const contenido = document.getElementById('carritoContenido');
        const lista = document.getElementById('carritoItems');
        const total = document.getElementById('carritoTotal');
        let ocupado = false;

        function boton(texto, clase, etiqueta, accion) {
            const b = formato.el('button', clase, texto);
            b.type = 'button';
            b.setAttribute('aria-label', etiqueta);
            b.addEventListener('click', accion);
            return b;
        }

        function fila(item) {
            const li = formato.el('li', 'resumenItem');

            const info = formato.el('div');
            info.append(
                formato.el('span', null, item.nombre),
                formato.el('span', 'resumenDetalle', `Talla ${item.talla} · ${item.color} · ${formato.pesos(item.precio)} c/u`),
            );

            const nombre = `${item.nombre}, talla ${item.talla}, ${item.color}`;
            // Si el stock bajó de lo que hay en el carrito, restar salta directo a lo disponible.
            const menor = Math.min(item.cantidad - 1, item.stock);
            const menos = boton('−', 'cuentaBtnSecundario', `Quitar una unidad de ${nombre}`,
                () => cambiar(() => api.patch(`/carritos/items/${item.id_item_carrito}/`, { cantidad: menor })));
            menos.disabled = menor < 1;
            const mas = boton('+', 'cuentaBtnSecundario', `Agregar una unidad de ${nombre}`,
                () => cambiar(() => api.patch(`/carritos/items/${item.id_item_carrito}/`, { cantidad: item.cantidad + 1 })));
            const quitar = boton('Eliminar', 'cuentaBtnPeligro', `Eliminar ${nombre}`,
                () => cambiar(() => api.delete(`/carritos/items/${item.id_item_carrito}/`)));

            const controles = formato.el('div', 'carritoControles');
            controles.append(menos, formato.el('span', 'carritoCantidad', item.cantidad), mas, quitar);

            li.append(info, controles, formato.el('span', 'resumenPrecio', formato.pesos(item.subtotal)));
            return li;
        }

        function pintar(carrito) {
            cargando.hidden = true;
            vacio.hidden = carrito.items.length > 0;
            contenido.hidden = carrito.items.length === 0;
            lista.replaceChildren(...carrito.items.map(fila));
            total.textContent = formato.pesos(carrito.total);
            sesion.actualizarCarrito(carrito.cantidad_items);
        }

        async function cargar() {
            try {
                pintar(await api.get('/carritos/me/'));
            } catch (err) {
                cargando.hidden = true;
                formularios.mensaje(caja, err.message);
            }
        }

        async function cambiar(peticion) {
            if (ocupado) return;
            ocupado = true;
            lista.setAttribute('aria-busy', 'true');
            formularios.mensaje(caja, '');
            try {
                await peticion();
            } catch (err) {
                const detalle = err.data && err.data.cantidad;
                formularios.mensaje(caja, detalle ? [].concat(detalle).join(' ') : err.message);
            }
            await cargar();
            lista.removeAttribute('aria-busy');
            ocupado = false;
        }

        cargar();
    });
})();
