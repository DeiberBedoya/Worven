/**
 * Pantalla de pago del modo de demostración (PAGO_DEMO en el backend). Ocupa el lugar del
 * checkout de Wompi: no cobra, solo lleva a pago-resultado.html con el resultado elegido.
 */
(function () {
    'use strict';

    if (!api.requerirAuth()) return;

    document.addEventListener('DOMContentLoaded', async () => {
        const texto = document.getElementById('demoOrden');
        const referencia = new URLSearchParams(window.location.search).get('referencia') || '';
        const partes = /^WRV-(\d+)-[0-9A-F]{8}$/.exec(referencia);
        if (!partes) {
            texto.textContent = 'No encontramos este pago. Ábrelo de nuevo desde "Mis pedidos".';
            return;
        }

        try {
            const [modo, orden] = await Promise.all([
                api.get('/pagos/modo/', { auth: false }),
                api.get(`/ordenes/${partes[1]}/`),
            ]);
            if (!modo.demo) {
                texto.textContent = 'Los pagos de demostración no están activos.';
                return;
            }
            texto.textContent = `Pedido #${orden.id_orden} · ${formato.pesos(orden.total)}`;
            if (orden.estado !== 'Pendiente' || orden.estado_pago === 'Aprobado') {
                texto.textContent += ' · Este pedido ya no se puede pagar.';
                return;
            }
        } catch (err) {
            if (err.status !== 401) texto.textContent = err.message;
            return;
        }

        const responder = (estado) => {
            const id = `DEMO-${referencia}-${estado}`;
            // replace: al volver atrás no se regresa a un pago que ya terminó.
            window.location.replace(`pago-resultado.html?id=${encodeURIComponent(id)}`);
        };
        document.getElementById('demoAprobar').addEventListener('click', () => responder('APPROVED'));
        document.getElementById('demoRechazar').addEventListener('click', () => responder('DECLINED'));
        document.getElementById('demoAcciones').hidden = false;
    });
})();
