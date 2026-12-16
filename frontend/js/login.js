(function () {
    'use strict';

    // Si ya hay sesión, no tiene sentido mostrar el login.
    if (api.estaAutenticado()) {
        window.location.replace(api.urlSiguiente('perfil.html'));
        return;
    }

    document.addEventListener('DOMContentLoaded', () => {
        const form = document.getElementById('formLogin');
        const enlaceRegistro = document.getElementById('enlaceRegistro');

        // Conserva ?next= al pasar a registro, para volver a donde iba el usuario.
        if (enlaceRegistro && window.location.search) {
            enlaceRegistro.href = 'registro.html' + window.location.search;
        }
        if (new URLSearchParams(window.location.search).has('next')) {
            formularios.mensaje(form, 'Inicia sesión para continuar.', 'info');
        }

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            formularios.limpiarErrores(form);
            const { correo, password } = formularios.datosDe(form);
            try {
                await formularios.conEnvio(form, () => api.login(correo, password));
                window.location.replace(api.urlSiguiente('index.html'));
            } catch (err) {
                if (err.status === 401) {
                    formularios.mensaje(form, 'Correo o contraseña incorrectos.');
                } else {
                    formularios.mostrarErrores(form, err);
                }
            }
        });
    });
})();
