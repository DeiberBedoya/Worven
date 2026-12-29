/** Historial de pedidos del cliente: estado, rastreo, pagar pendientes y cancelar. */
(function () {
    'use strict';

    if (!api.requerirAuth()) return;

    const { el, pesos, fecha } = formato;

    function insignia(texto, prefijo) {
        const span = el('span', `insignia insignia${prefijo}${texto}`, texto);
        return span;
    }

    async function verDetalle(orden, contenedor, boton) {
        if (!contenedor.hidden) {
            contenedor.hidden = true;
            boton.textContent = 'Ver detalle';
            return;
        }
        boton.disabled = true;
        try {
            const detalle = await api.get(`/ordenes/${orden.id_orden}/`);
            contenedor.replaceChildren();

            const lista = el('ul', 'pedidoItems');
            detalle.items.forEach((item) => {
                const li = el('li');
                li.append(
                    el('span', null, `${item.cantidad} x ${item.nombre_producto} (${item.talla} / ${item.color})`),
                    el('span', null, pesos(item.subtotal)),
                );
                lista.append(li);
            });

            const envio = el('p', 'pedidoEnvio',
                `Envío a: ${detalle.direccion_envio}, ${detalle.ciudad_envio} · Tel. ${detalle.telefono_envio}`);
            contenedor.append(lista, envio);
            if (detalle.codigo_rastreo) {
                contenedor.append(el('p', 'pedidoRastreo', `Código de rastreo: ${detalle.codigo_rastreo}`));
            }
            // Solo se muestran los pasos que ya ocurrieron.
            [['Enviado', detalle.fecha_envio], ['Entregado', detalle.fecha_entrega], ['Cancelado', detalle.fecha_cancelacion]]
                .filter(([, cuando]) => cuando)
                .forEach(([paso, cuando]) => contenedor.append(el('p', 'pedidoEnvio', `${paso} el ${fecha(cuando)}`)));
            contenedor.hidden = false;
            boton.textContent = 'Ocultar detalle';
        } catch (err) {
            if (err.status !== 401) alert(err.message);
        } finally {
            boton.disabled = false;
        }
    }

    async function pagar(orden, boton) {
        boton.disabled = true;
        try {
            const pago = await api.post(`/ordenes/${orden.id_orden}/pagar/`);
            window.location.assign(pago.url_checkout);
        } catch (err) {
            boton.disabled = false;
            if (err.status !== 401) {
                const items = err.data && Array.isArray(err.data.items) ? ` ${err.data.items.join(' ')}` : '';
                alert(err.message + items);
            }
        }
    }

    async function cancelar(orden, boton, recargar) {
        if (!confirm(`¿Cancelar el pedido #${orden.id_orden}?`)) return;
        boton.disabled = true;
        try {
            await api.patch(`/ordenes/${orden.id_orden}/cancelar/`);
            await recargar();
        } catch (err) {
            boton.disabled = false;
            if (err.status !== 401) alert(err.message);
        }
    }

    function tarjeta(orden, recargar) {
        const art = el('article', 'pedido');

        const cabecera = el('div', 'pedidoCabecera');
        const titulo = el('div');
        titulo.append(el('h2', 'pedidoTitulo', `Pedido #${orden.id_orden}`), el('span', 'pedidoFecha', fecha(orden.fecha)));
        cabecera.append(titulo, el('strong', 'pedidoTotal', pesos(orden.total)));

        const estados = el('div', 'pedidoEstados');
        estados.append(
            el('span', 'pedidoEtiqueta', 'Envío:'), insignia(orden.estado, 'Envio'),
            el('span', 'pedidoEtiqueta', 'Pago:'), insignia(orden.estado_pago, 'Pago'),
        );

        const acciones = el('div', 'pedidoAcciones');
        const detalle = el('div', 'pedidoDetalle');
        detalle.hidden = true;

        const botonDetalle = el('button', 'cuentaBtnSecundario', 'Ver detalle');
        botonDetalle.type = 'button';
        botonDetalle.addEventListener('click', () => verDetalle(orden, detalle, botonDetalle));
        acciones.append(botonDetalle);

        if (orden.estado === 'Pendiente' && orden.estado_pago !== 'Aprobado') {
            const botonPagar = el('button', 'cuentaBtn cuentaBtnPequeno',
                orden.estado_pago === 'Rechazado' ? 'Reintentar pago' : 'Pagar');
            botonPagar.type = 'button';
            botonPagar.addEventListener('click', () => pagar(orden, botonPagar));
            acciones.append(botonPagar);
        }
        if (orden.estado === 'Pendiente') {
            const botonCancelar = el('button', 'cuentaBtnPeligro', 'Cancelar pedido');
            botonCancelar.type = 'button';
            botonCancelar.addEventListener('click', () => cancelar(orden, botonCancelar, recargar));
            acciones.append(botonCancelar);
        }

        art.append(cabecera, estados, acciones, detalle);
        return art;
    }

    document.addEventListener('DOMContentLoaded', () => {
        const lista = document.getElementById('listaPedidos');
        const vacio = document.getElementById('sinPedidos');
        const error = document.getElementById('errorPedidos');

        async function cargar() {
            try {
                const ordenes = await api.get('/ordenes/');
                lista.replaceChildren(...ordenes.map((o) => tarjeta(o, cargar)));
                vacio.hidden = ordenes.length > 0;
                error.hidden = true;
            } catch (err) {
                if (err.status === 401) return;
                error.textContent = err.message;
                error.hidden = false;
            }
        }
        cargar();
    });
})();
