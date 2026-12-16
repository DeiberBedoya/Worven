/**
 * Resultado del pago. Wompi redirige aquí con ?id=<id de transacción>.
 * El backend consulta la transacción a Wompi (no se confía en la URL) y
 * actualiza la orden. Si el pago sigue en proceso, se reintenta unas veces.
 */
(function () {
    'use strict';

    if (!api.requerirAuth()) return;

    const INTENTOS = 6;
    const ESPERA_MS = 3000;

    const ESTADOS = {
        Aprobado: {
            icono: 'fa-circle-check', clase: 'exito', titulo: '¡Pago aprobado!',
            texto: 'Recibimos tu pago. Puedes ver el estado del envío en "Mis pedidos".',
        },
        Rechazado: {
            icono: 'fa-circle-xmark', clase: 'error', titulo: 'El pago no fue aprobado',
            texto: 'No se realizó ningún cobro. Puedes intentarlo de nuevo desde "Mis pedidos".',
        },
        Pendiente: {
            icono: 'fa-clock', clase: 'info', titulo: 'Tu pago está en proceso',
            texto: 'Algunos medios (como PSE) tardan unos minutos. Revisa el estado en "Mis pedidos".',
        },
    };

    function pintar(estadoPago, orden) {
        const info = ESTADOS[estadoPago] || ESTADOS.Pendiente;
        const caja = document.getElementById('resultado');
        caja.dataset.tipo = info.clase;
        document.getElementById('resultadoIcono').className = `fa-solid ${info.icono} resultadoIcono`;
        document.getElementById('resultadoTitulo').textContent = info.titulo;
        document.getElementById('resultadoTexto').textContent = info.texto;
        if (orden) {
            document.getElementById('resultadoOrden').textContent =
                `Pedido #${orden.id_orden} · ${formato.pesos(orden.total)}`;
        }
    }

    const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

    document.addEventListener('DOMContentLoaded', async () => {
        const idTransaccion = new URLSearchParams(window.location.search).get('id');
        if (!idTransaccion) {
            pintar('Pendiente');
            document.getElementById('resultadoTexto').textContent =
                'No recibimos información del pago. Revisa el estado de tu pedido en "Mis pedidos".';
            return;
        }

        for (let intento = 1; intento <= INTENTOS; intento += 1) {
            try {
                const orden = await api.post('/pagos/wompi/confirmar/', { id_transaccion: idTransaccion });
                pintar(orden.estado_pago, orden);
                if (orden.estado_pago === 'Aprobado') sesion.actualizarCarrito(); // el backend vació el carrito
                if (orden.estado_pago !== 'Pendiente') return;
            } catch (err) {
                if (err.status === 401) return;
                if (err.status === 404) {
                    pintar('Rechazado');
                    document.getElementById('resultadoTitulo').textContent = 'No encontramos este pago';
                    document.getElementById('resultadoTexto').textContent = err.message;
                    return;
                }
                pintar('Pendiente');
            }
            if (intento < INTENTOS) await esperar(ESPERA_MS);
        }
    });
})();
