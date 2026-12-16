/**
 * producto.js — Vista de un producto (producto.html?id=N) con selector de color y talla.
 * Al carrito se agrega la variante (id_variante), no el producto.
 */
(function () {
    'use strict';

    const ORDEN_TALLAS = ['XS', 'S', 'M', 'L', 'XL', 'XXL'];

    document.addEventListener('DOMContentLoaded', async () => {
        const estado = document.getElementById('productoEstado');
        const contenido = document.getElementById('productoContenido');
        const form = document.getElementById('formAgregar');
        const campoCantidad = document.getElementById('cantidad');
        const disponibles = document.getElementById('disponibles');
        const agregar = form.querySelector('[type="submit"]');
        const eleccion = { color: null, talla: null };
        let variantes = [];

        const id = new URLSearchParams(window.location.search).get('id');
        if (!/^\d+$/.test(id || '')) {
            estado.textContent = 'No encontramos este producto.';
            return;
        }

        function elegida() {
            return variantes.find((v) => v.color === eleccion.color && v.talla === eleccion.talla);
        }

        /**
         * El color manda: se deshabilita solo si no queda en ninguna talla.
         * Las tallas se deshabilitan según el color elegido.
         */
        function hayStock(campo, valor) {
            return variantes.some((v) => v[campo] === valor && v.stock > 0
                && (campo === 'color' || !eleccion.color || v.color === eleccion.color));
        }

        function pintarOpciones(contenedor, campo, valores) {
            contenedor.replaceChildren(...valores.map((valor) => {
                const activa = eleccion[campo] === valor;
                const disponible = hayStock(campo, valor);
                const b = formato.el('button', 'opcion', disponible ? valor : `${valor} (agotado)`);
                b.type = 'button';
                b.disabled = !disponible && !activa;
                b.setAttribute('aria-pressed', String(activa));
                b.addEventListener('click', () => {
                    eleccion[campo] = activa ? null : valor;
                    // Al cambiar de color se suelta la talla si en ese color no queda.
                    if (eleccion.talla && !hayStock('talla', eleccion.talla)) eleccion.talla = null;
                    formularios.mensaje(form, '');
                    actualizar();
                    // Los botones se vuelven a crear: se devuelve el foco al mismo.
                    const nuevo = [...contenedor.children][valores.indexOf(valor)];
                    if (nuevo) nuevo.focus();
                });
                return b;
            }));
        }

        function actualizar() {
            const colores = [...new Set(variantes.map((v) => v.color))].sort();
            const tallas = [...new Set(variantes.map((v) => v.talla))]
                .sort((a, b) => ORDEN_TALLAS.indexOf(a) - ORDEN_TALLAS.indexOf(b));
            pintarOpciones(document.getElementById('opcionesColor'), 'color', colores);
            pintarOpciones(document.getElementById('opcionesTalla'), 'talla', tallas);

            const variante = elegida();
            const stock = variante ? variante.stock : 0;
            agregar.disabled = stock < 1;
            campoCantidad.disabled = stock < 1;
            campoCantidad.max = stock || '';
            if (stock && Number(campoCantidad.value) > stock) campoCantidad.value = stock;

            if (!variantes.some((v) => v.stock > 0)) {
                disponibles.textContent = 'Producto agotado.';
            } else if (!eleccion.color || !eleccion.talla) {
                disponibles.textContent = 'Elige color y talla.';
            } else if (stock) {
                disponibles.textContent = stock === 1 ? 'Queda 1 unidad.' : `${stock} unidades disponibles.`;
            } else {
                disponibles.textContent = 'Esa combinación no está disponible.';
            }
        }

        async function cargar() {
            const producto = await api.get(`/productos/${id}/`, { auth: false });
            variantes = producto.variantes;

            const imagen = document.getElementById('productoImagen');
            if (producto.imagen_principal) imagen.src = producto.imagen_principal;
            imagen.alt = producto.nombre;
            document.title = `${producto.nombre} | Worven`;
            document.getElementById('productoNombre').textContent = producto.nombre;
            document.getElementById('productoPrecio').textContent = formato.pesos(producto.precio);
            document.getElementById('productoDescripcion').textContent = producto.descripcion;

            actualizar();
            estado.hidden = true;
            contenido.hidden = false;
        }

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const variante = elegida();
            if (!variante) return;
            if (!api.estaAutenticado()) {
                api.redirigirALogin();
                return;
            }
            formularios.limpiarErrores(form);
            const cantidad = Number(campoCantidad.value);
            if (!Number.isInteger(cantidad) || cantidad < 1) {
                formularios.mensaje(form, 'Escribe una cantidad de 1 o más.');
                return;
            }
            try {
                await formularios.conEnvio(form, () => api.post('/carritos/items/', { id_variante: variante.id, cantidad }));
                formularios.mensaje(form, 'Agregado a tu carrito.', 'exito');
                sesion.actualizarCarrito();
            } catch (err) {
                // El stock pudo cambiar mientras la página estaba abierta.
                formularios.mostrarErrores(form, err);
            }
        });

        try {
            await cargar();
        } catch (err) {
            estado.textContent = err.status === 404 ? 'No encontramos este producto.' : err.message;
        }
    });
})();
