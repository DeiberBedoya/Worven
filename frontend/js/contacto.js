/** Formulario de contactanos.html → POST /api/contacto/ (público, sin token). */
(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', () => {
        const form = document.getElementById('formContacto');
        if (!form) return;

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            formularios.limpiarErrores(form);
            const { nombre, correo, mensaje } = formularios.datosDe(form);
            try {
                const respuesta = await formularios.conEnvio(form, () =>
                    api.post('/contacto/', { nombre, correo, mensaje }, { auth: false }));
                form.reset();
                formularios.mensaje(form, respuesta.confirmacion, 'exito');
            } catch (err) {
                if (err.status === 429) {
                    formularios.mensaje(form, 'Enviaste varios mensajes seguidos. Intenta de nuevo en un rato.');
                } else {
                    formularios.mostrarErrores(form, err);
                }
            }
        });
    });
})();
