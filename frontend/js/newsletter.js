/** Formulario de newsletter del footer (todas las páginas) → POST /api/newsletter/. */
(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('.newsletterForm').forEach((form) => {
            form.addEventListener('submit', async (e) => {
                e.preventDefault();
                formularios.limpiarErrores(form);
                const { correo } = formularios.datosDe(form);
                if (!correo) {
                    formularios.mensaje(form, 'Escribe tu correo para suscribirte.');
                    return;
                }
                try {
                    const respuesta = await formularios.conEnvio(form, () =>
                        api.post('/newsletter/', { correo }, { auth: false }));
                    form.reset();
                    formularios.mensaje(form, respuesta.confirmacion, 'exito');
                } catch (err) {
                    let texto = err.message;
                    if (err.status === 429) {
                        texto = 'Demasiados intentos seguidos. Intenta de nuevo en un rato.';
                    } else if (err.data && Array.isArray(err.data.correo)) {
                        texto = err.data.correo[0];
                    }
                    formularios.mensaje(form, texto);
                }
            });
        });
    });
})();
