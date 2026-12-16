(function () {
    'use strict';

    if (!api.requerirAuth()) return;

    document.addEventListener('DOMContentLoaded', async () => {
        const form = document.getElementById('formPerfil');
        const saludo = document.getElementById('saludo');
        const botonLogout = document.getElementById('botonLogout');

        botonLogout.addEventListener('click', async () => {
            botonLogout.disabled = true;
            await api.logout({ redirigir: 'index.html' });
        });

        function pintar(perfil) {
            saludo.textContent = `Hola, ${perfil.nombre}`;
            form.elements.correo.value = perfil.correo || '';
            form.elements.nombre.value = perfil.nombre || '';
            form.elements.apellido.value = perfil.apellido || '';
            form.elements.direccion.value = perfil.direccion || '';
            form.elements.telefono.value = perfil.telefono || '';
        }

        try {
            pintar(await api.get('/usuarios/me/'));
            form.hidden = false;
        } catch (err) {
            // Un 401 ya redirige al login desde api.js.
            if (err.status !== 401) {
                saludo.textContent = 'No pudimos cargar tu perfil.';
                formularios.mensaje(form, err.message);
                form.hidden = false;
            }
            return;
        }

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            formularios.limpiarErrores(form);
            const { nombre, direccion, telefono } = formularios.datosDe(form);
            try {
                await formularios.conEnvio(form, () => api.patch('/usuarios/me/', { nombre, direccion, telefono }));
                pintar(await api.get('/usuarios/me/'));
                formularios.mensaje(form, 'Tus datos se guardaron.', 'exito');
            } catch (err) {
                formularios.mostrarErrores(form, err);
            }
        });
    });
})();
