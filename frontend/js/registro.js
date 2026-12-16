(function () {
    'use strict';

    if (api.estaAutenticado()) {
        window.location.replace(api.urlSiguiente('perfil.html'));
        return;
    }

    document.addEventListener('DOMContentLoaded', () => {
        const form = document.getElementById('formRegistro');
        const enlaceLogin = document.getElementById('enlaceLogin');
        if (enlaceLogin && window.location.search) {
            enlaceLogin.href = 'login.html' + window.location.search;
        }

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            formularios.limpiarErrores(form);
            const { nombre, apellido, correo, password, confirmar } = formularios.datosDe(form);

            if (password !== confirmar) {
                formularios.mostrarErrores(form, { data: { confirmar: ['Las contraseñas no coinciden.'] } });
                return;
            }

            try {
                await formularios.conEnvio(form, () => api.registro({ nombre, apellido, correo, password }));
                window.location.replace(api.urlSiguiente('index.html'));
            } catch (err) {
                formularios.mostrarErrores(form, err);
            }
        });
    });
})();
