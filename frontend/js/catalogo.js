/**
 * catalogo.js — Catálogo de camisetas.html con datos de GET /api/productos/.
 *
 * Filtra por categoría, ordena y pagina contra la API. Los datos se pintan
 * con textContent / createElement, nunca con innerHTML (ver docs/frontend-api.md).
 */
(function () {
    'use strict';

    const grid = document.querySelector('.gridProductos');
    if (!grid) return;

    const total = document.querySelector('.filtros .total');
    const botonCategoria = document.querySelector('.botonCategoria');
    const listaCategorias = document.querySelector('.listaCategorias');
    const orden = document.querySelector('#orden');
    const botonesVista = document.querySelectorAll('[data-vista]');
    const estado = document.querySelector('.estadoCatalogo');
    const paginacion = document.querySelector('.paginacion');
    const contador = paginacion.querySelector('.contador');
    const progreso = paginacion.querySelector('.progreso');
    const botonMas = paginacion.querySelector('.btnMostrar');

    const pesos = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 });

    let categoria = '';
    let pagina = 1;
    let mostrados = 0;
    let peticion = null; // AbortController de la carga en curso

    function tarjeta(producto) {
        const articulo = document.createElement('article');
        articulo.className = 'producto';

        const imagen = document.createElement('img');
        imagen.loading = 'lazy';
        imagen.alt = producto.nombre;
        if (producto.imagen_principal) {
            imagen.src = producto.imagen_principal;
        } else {
            imagen.src = 'img/Isotipo.png';
            imagen.className = 'sinImagen';
        }

        const nombre = document.createElement('h3');
        nombre.textContent = producto.nombre;

        const precio = document.createElement('p');
        const fuerte = document.createElement('strong');
        fuerte.textContent = pesos.format(Number(producto.precio));
        precio.append(fuerte);

        const enlace = document.createElement('a');
        enlace.href = `producto.html?id=${encodeURIComponent(producto.id)}`;
        enlace.append(imagen, nombre, precio);
        articulo.append(enlace);
        return articulo;
    }

    function mostrarEstado(mensaje, reintentar) {
        estado.hidden = !mensaje;
        estado.textContent = mensaje || '';
        if (reintentar) {
            const boton = document.createElement('button');
            boton.type = 'button';
            boton.className = 'btnMostrar';
            boton.textContent = 'Reintentar';
            boton.addEventListener('click', reintentar);
            estado.append(' ', boton);
        }
    }

    function actualizarPaginacion(cuenta, hayMas) {
        total.textContent = cuenta === 1 ? '1 Producto' : `${cuenta} Productos`;
        paginacion.hidden = cuenta === 0;
        contador.textContent = `Mostrando ${mostrados} de ${cuenta}`;
        progreso.style.width = cuenta ? `${(mostrados / cuenta) * 100}%` : '0';
        botonMas.hidden = !hayMas;
    }

    /** Carga una página. Con pagina = 1 reemplaza el listado; si no, lo extiende. */
    async function cargar(numero) {
        if (peticion) peticion.abort();
        const actual = (peticion = new AbortController());

        const parametros = new URLSearchParams({ ordering: orden.value, page: numero });
        if (categoria) parametros.set('categoria', categoria);

        if (numero === 1) {
            grid.replaceChildren();
            mostrados = 0;
            paginacion.hidden = true;
            total.textContent = '';
        }
        botonMas.disabled = true;
        grid.setAttribute('aria-busy', 'true');
        mostrarEstado('Cargando productos…');

        try {
            const datos = await api.get(`/productos/?${parametros}`, { auth: false, signal: actual.signal });
            if (actual !== peticion) return;

            grid.append(...datos.results.map(tarjeta));
            mostrados += datos.results.length;
            pagina = numero;
            actualizarPaginacion(datos.count, Boolean(datos.next));
            mostrarEstado(datos.count === 0 ? 'No hay productos disponibles' : '');
        } catch (error) {
            if (actual !== peticion) return;
            mostrarEstado('No pudimos cargar los productos.', () => cargar(numero));
        } finally {
            if (actual === peticion) {
                botonMas.disabled = false;
                grid.removeAttribute('aria-busy');
            }
        }
    }

    botonCategoria.addEventListener('click', () => {
        const abrir = listaCategorias.hidden;
        listaCategorias.hidden = !abrir;
        botonCategoria.setAttribute('aria-expanded', String(abrir));
        botonCategoria.textContent = abrir ? 'Categoría −' : 'Categoría +';
    });

    listaCategorias.addEventListener('click', (evento) => {
        const boton = evento.target.closest('[data-categoria]');
        if (!boton) return;
        categoria = boton.dataset.categoria;
        listaCategorias.querySelectorAll('[data-categoria]').forEach((otro) => {
            otro.setAttribute('aria-pressed', String(otro === boton));
        });
        cargar(1);
    });

    orden.addEventListener('change', () => cargar(1));
    botonMas.addEventListener('click', () => cargar(pagina + 1));

    botonesVista.forEach((boton) => {
        boton.addEventListener('click', () => {
            grid.classList.toggle('lista', boton.dataset.vista === 'lista');
            botonesVista.forEach((otro) => otro.setAttribute('aria-pressed', String(otro === boton)));
        });
    });

    cargar(1);
})();
