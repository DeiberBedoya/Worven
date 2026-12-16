/**
 * Checkout: resumen del carrito + datos de envío → crea la orden → redirige a Wompi.
 * Se llega desde el carrito (botón "Finalizar compra" → checkout.html).
 */
(function () {
    'use strict';

    if (!api.requerirAuth()) return;

    const { el, pesos } = formato;

    function pintarResumen(carrito) {
        const lista = document.getElementById('resumenItems');
        lista.replaceChildren();
        carrito.items.forEach((item) => {
            const li = el('li', 'resumenItem');
            const info = el('div');
            info.append(
                el('strong', null, item.nombre),
                el('span', 'resumenDetalle', `Talla ${item.talla} · ${item.color} · x${item.cantidad}`),
            );
            li.append(info, el('span', 'resumenPrecio', pesos(item.subtotal)));
            lista.append(li);
        });
        document.getElementById('resumenTotal').textContent = pesos(carrito.total);
    }

    function mostrarProblemasDeStock(form, err) {
        const items = err.data && Array.isArray(err.data.items) ? err.data.items : null;
        if (!items) return false;
        formularios.mensaje(form, `${err.data.detail} ${items.join(' ')}`);
        return true;
    }

    async function avisarSiEsDemo() {
        try {
            const { demo } = await api.get('/pagos/modo/', { auth: false });
            if (demo) {
                document.getElementById('avisoPago').textContent =
                    'Pago de demostración: no se cobra dinero ni se piden datos de tarjeta.';
            }
        } catch { /* si falla se queda el texto normal; la página de pago vuelve a avisar */ }
    }

    document.addEventListener('DOMContentLoaded', async () => {
        avisarSiEsDemo();
        const form = document.getElementById('formCheckout');
        const vacio = document.getElementById('carritoVacio');
        const contenido = document.getElementById('checkoutContenido');

        let carrito;
        try {
            const [datosCarrito, perfil] = await Promise.all([api.get('/carritos/me/'), api.get('/usuarios/me/')]);
            carrito = datosCarrito;
            // Prellena con los datos del perfil para no escribirlos cada vez.
            form.elements.direccion_envio.value = perfil.direccion || '';
            form.elements.telefono_envio.value = perfil.telefono || '';
        } catch (err) {
            if (err.status !== 401) {
                contenido.hidden = false;
                formularios.mensaje(form, err.message);
            }
            return;
        }

        if (!carrito.items.length) {
            vacio.hidden = false;
            return;
        }
        pintarResumen(carrito);
        contenido.hidden = false;

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            formularios.limpiarErrores(form);
            const datos = formularios.datosDe(form);

            try {
                await formularios.conEnvio(form, async () => {
                    const orden = await api.post('/ordenes/', datos);
                    const pago = await api.post(`/ordenes/${orden.id_orden}/pagar/`);
                    // Se recuerda la orden por si el cliente vuelve sin pasar por Wompi.
                    sessionStorage.setItem('worven.ultimaOrden', String(orden.id_orden));
                    window.location.assign(pago.url_checkout);
                    // Mantiene el botón deshabilitado mientras el navegador cambia de página.
                    await new Promise(() => {});
                });
            } catch (err) {
                if (!mostrarProblemasDeStock(form, err)) formularios.mostrarErrores(form, err);
            }
        });
    });
})();
