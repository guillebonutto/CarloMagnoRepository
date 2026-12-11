/* POS web · Carlo Magno */
(function () {
    'use strict';

    const CFG = JSON.parse(document.getElementById('pos-config').textContent || '{}');
    const $ = (sel) => document.querySelector(sel);
    const $$ = (sel) => Array.from(document.querySelectorAll(sel));

    const state = {
        productos: [],
        categoria: '',
        busqueda: '',
        cart: [],
        modalProducto: null,
        varianteId: null,
    };

    function esc(value) {
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function norm(value) {
        return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    }

    function money(value) {
        return '$' + Number(value || 0).toLocaleString('es-AR', {
            minimumFractionDigits: 2, maximumFractionDigits: 2,
        });
    }

    function getCookie(name) {
        const parts = document.cookie ? document.cookie.split(';') : [];
        for (const part of parts) {
            const item = part.trim();
            if (item.startsWith(name + '=')) return decodeURIComponent(item.slice(name.length + 1));
        }
        return '';
    }

    function toast(message, tipo) {
        const box = document.createElement('div');
        box.className = 'toast ' + (tipo || 'info');
        box.textContent = message;
        $('#toasts').appendChild(box);
        setTimeout(() => box.remove(), 3800);
    }

    function setSync(clase, texto) {
        const el = $('#sync-status');
        el.className = 'sync-status' + (clase ? ' ' + clase : '');
        el.lastElementChild.textContent = texto;
    }

    async function api(url, options) {
        const opts = options || {};
        const headers = { 'Accept': 'application/json', 'X-CSRFToken': getCookie('csrftoken') };
        if (opts.body) headers['Content-Type'] = 'application/json';
        const response = await fetch(url, Object.assign({}, opts, {
            headers: headers, credentials: 'same-origin',
        }));
        let data;
        try { data = await response.json(); }
        catch (err) { throw new Error('El servidor no devolvió una respuesta válida.'); }
        if (!response.ok || data.ok === false) {
            throw new Error(data.error || ('Error del servidor (' + response.status + ')'));
        }
        return data;
    }

    function optionsHtml(items) {
        return (items || []).map((it) =>
            `<option value="${esc(it.value)}">${esc(it.label)}</option>`
        ).join('');
    }

    /* ------------------ Catálogo ------------------ */

    async function cargarCatalogo() {
        setSync('', 'Consultando el servidor…');
        try {
            const data = await api('/pos/api/catalogo/');
            state.productos = data.productos || [];
            renderCategorias(data.categorias || []);
            renderProductos();
            renderInventario();
            setSync('online', `${state.productos.length} productos · en vivo`);
        } catch (err) {
            setSync('offline', 'Sin conexión con el servidor');
            $('#catalogo-estado').style.display = 'block';
            $('#catalogo-estado').textContent = 'No se pudo cargar el catálogo: ' + err.message;
            toast(err.message, 'error');
        }
    }

    function renderCategorias(categorias) {
        const all = ['Todos'].concat(categorias);
        if (state.categoria && !all.includes(state.categoria)) state.categoria = '';
        $('#chips-categorias').innerHTML = all.map((cat) => {
            const value = cat === 'Todos' ? '' : cat;
            const active = state.categoria === value ? ' active' : '';
            return `<button type="button" class="chip${active}" data-cat="${esc(value)}">${esc(cat)}</button>`;
        }).join('');
    }

    function renderProductos() {
        const q = norm(state.busqueda);
        const lista = state.productos.filter((p) => {
            const porCategoria = !state.categoria || p.categoria === state.categoria;
            const porTexto = !q || norm(p.nombre + ' ' + p.codigo).includes(q);
            return porCategoria && porTexto;
        });

        $('#grid-productos').innerHTML = lista.map((p) => {
            const iniciales = p.nombre.split(/\s+/).filter(Boolean).slice(0, 2)
                .map((w) => w[0]).join('').toUpperCase();
            const media = p.imagen
                ? `<img src="${esc(p.imagen)}" alt="${esc(p.nombre)}" loading="lazy" />`
                : esc(iniciales);
            const cls = p.stock <= 0 ? 'danger' : (p.stock <= 2 ? 'warn' : 'ok');
            const label = p.stock <= 0 ? 'Sin stock' : (p.stock <= 2 ? `¡${p.stock}!` : `${p.stock} u.`);
            return `<button type="button" class="product-card" data-id="${p.id}" title="${esc(p.nombre)}">
                <div class="product-media">${media}</div>
                <span class="stock-badge badge ${cls}">${label}</span>
                <div class="product-body">
                    <div class="product-name">${esc(p.nombre)}</div>
                    <div class="product-code">${esc(p.codigo || 'Sin código')}</div>
                    <div class="product-bottom"><span class="product-price">${money(p.precio)}</span></div>
                </div>
            </button>`;
        }).join('');

        const estado = $('#catalogo-estado');
        estado.style.display = lista.length ? 'none' : 'block';
        estado.textContent = 'No hay productos que coincidan con el filtro.';
    }

    /* ------------------ Variantes y carrito ------------------ */

    function abrirProducto(id) {
        const producto = state.productos.find((p) => p.id === id);
        if (!producto) return;
        const disponibles = producto.variantes.filter((v) => v.stock > 0);
        if (!disponibles.length) {
            toast('Ese producto no tiene stock disponible.', 'error');
            return;
        }
        if (disponibles.length === 1) {
            agregarItem(producto, disponibles[0], 1);
            return;
        }
        state.modalProducto = producto;
        state.varianteId = disponibles[0].stock_id;
        $('#modal-titulo').textContent = producto.nombre;
        $('#modal-sub').textContent = `${producto.codigo || 'Sin código'} · ${money(producto.precio)}`;
        $('#modal-cantidad').value = 1;
        renderVariantes(producto);
        $('#modal-producto').classList.remove('hidden');
    }

    function renderVariantes(producto) {
        $('#modal-variantes').innerHTML = producto.variantes.map((v) => {
            const agotado = v.stock <= 0;
            const selected = state.varianteId === v.stock_id ? ' selected' : '';
            return `<button type="button" class="variante${selected}${agotado ? ' agotado' : ''}"
                        data-id="${v.stock_id}" ${agotado ? 'disabled' : ''}>
                <span class="swatch" style="background:${esc(v.hex)}"></span>${esc(v.color)}
                <div><strong>${esc(v.talle)}</strong></div>
                <span class="v-stock">${agotado ? 'Agotado' : v.stock + ' unidades'}</span>
            </button>`;
        }).join('');
    }

    function agregarItem(producto, variante, cantidadRaw) {
        const cantidad = Math.max(1, parseInt(cantidadRaw, 10) || 1);
        if (cantidad > variante.stock) {
            toast(`Solo hay ${variante.stock} unidades disponibles.`, 'error');
            return;
        }
        const key = [producto.id, variante.color_id || 0, variante.talle_id || 0].join('|');
        const existente = state.cart.find((it) => it.key === key);
        if (existente) {
            if (existente.cantidad + cantidad > variante.stock) {
                toast(`Solo hay ${variante.stock} unidades disponibles.`, 'error');
                return;
            }
            existente.cantidad += cantidad;
        } else {
            state.cart.push({
                key: key,
                producto_id: producto.id,
                codigo: producto.codigo,
                nombre: producto.nombre,
                precio: producto.precio,
                color_id: variante.color_id,
                talle_id: variante.talle_id,
                color: variante.color,
                talle: variante.talle,
                stock: variante.stock,
                cantidad: cantidad,
            });
        }
        renderCart();
        toast(`${producto.nombre} agregado.`, 'ok');
    }

    function cambiarCantidad(key, delta) {
        const item = state.cart.find((it) => it.key === key);
        if (!item) return;
        item.cantidad += delta;
        if (item.cantidad < 1 || item.cantidad > item.stock) {
            state.cart = state.cart.filter((it) => it.key !== key);
        }
        renderCart();
    }

    function renderCart() {
        const lines = $('#cart-lines');
        if (!state.cart.length) {
            lines.innerHTML = '<div class="empty-state">El carrito está vacío.<br />Tocá un producto para empezar.</div>';
        } else {
            lines.innerHTML = state.cart.map((it) => `<div class="cart-item">
                <div>
                    <div class="cart-item-name">${esc(it.nombre)}</div>
                    <div class="cart-item-meta">${esc(it.codigo || '')} · ${esc(it.color)} / ${esc(it.talle)}</div>
                    <div class="qty-controls">
                        <button type="button" data-act="dec" data-key="${esc(it.key)}" aria-label="Quitar una">−</button>
                        <span>${it.cantidad}</span>
                        <button type="button" data-act="inc" data-key="${esc(it.key)}" aria-label="Agregar una">+</button>
                        <button type="button" class="remove" data-act="del" data-key="${esc(it.key)}" aria-label="Eliminar">×</button>
                    </div>
                </div>
                <div class="cart-item-sub">${money(it.precio * it.cantidad)}</div>
            </div>`).join('');
        }
        const unidades = state.cart.reduce((sum, it) => sum + it.cantidad, 0);
        $('#cart-count').textContent = `${unidades} ${unidades === 1 ? 'ítem' : 'ítems'}`;
        calcular();
    }

    function calcular() {
        const subtotal = state.cart.reduce((sum, it) => sum + it.precio * it.cantidad, 0);
        const descuento = Math.max(0, parseFloat($('#descuento').value) || 0);
        const recibido = Math.max(0, parseFloat($('#recibido').value) || 0);
        const total = Math.max(0, subtotal - descuento);
        const vuelto = recibido > total ? recibido - total : 0;
        $('#subtotal').textContent = money(subtotal);
        $('#total').textContent = money(total);
        $('#vuelto').textContent = money(vuelto);
        return { subtotal, descuento, recibido, total, vuelto };
    }

    /* ------------------ Cobro ------------------ */

    async function cobrar(estado) {
        if (!state.cart.length) {
            toast('El carrito está vacío.', 'error');
            return;
        }
        const importes = calcular();
        const itemsVenta = state.cart.map((it) => ({
            producto_id: it.producto_id,
            color_id: it.color_id,
            talle_id: it.talle_id,
            cantidad: it.cantidad,
            precio_unitario: it.precio,
        }));
        const medio = $('#medio-pago').value;
        if (estado === 'COBRADA' && medio === 'EFECTIVO' && importes.recibido > 0 && importes.recibido < importes.total) {
            if (!confirm(`Recibiste ${money(importes.recibido)} y el total es ${money(importes.total)}. ¿Cobrar igual?`)) return;
        }

        const payload = {
            items: itemsVenta,
            tipo_comprobante: $('#tipo-comprobante').value,
            medio_pago: medio,
            descuento: importes.descuento,
            estado: estado,
        };

        const boton = estado === 'COBRADA' ? $('#btn-cobrar') : $('#btn-suspender');
        boton.disabled = true;
        try {
            const result = await api('/pos/api/ventas/', {
                method: 'POST', body: JSON.stringify(payload),
            });
            mostrarRecibo(result.venta, importes.vuelto);
            state.cart = [];
            $('#descuento').value = '0';
            $('#recibido').value = '0';
            renderCart();
            toast(`${result.venta.numero} registrada por ${money(result.venta.total)}.`, 'ok');
            cargarCatalogo();
            if ($('#view-dashboard').classList.contains('active')) cargarResumen();
        } catch (err) {
            toast(err.message, 'error');
        } finally {
            boton.disabled = false;
        }
    }

    function mostrarRecibo(venta, vuelto) {
        const items = state.cart.map((it) => `<div class="line">
            <span>${it.cantidad} × ${esc(it.nombre)}</span><span>${money(it.precio * it.cantidad)}</span>
        </div>`).join('');
        $('#recibo-contenido').innerHTML = `<div class="receipt">
            <div class="head"><strong>CARLO MAGNO</strong><span>Punto de Venta</span></div>
            <div class="line"><span>Comprobante</span><strong>${esc(venta.numero)}</strong></div>
            <div class="line"><span>Fecha</span><span>${new Date().toLocaleString('es-AR')}</span></div>
            <div class="line"><span>Estado</span><span>${esc(venta.estado)}</span></div>
            <div style="border-bottom:1px dashed var(--muted);margin:9px 0"></div>
            ${items}
            <div class="line total"><span>TOTAL</span><span>${money(venta.total)}</span></div>
            ${vuelto ? `<div class="line"><span>Vuelto</span><span>${money(vuelto)}</span></div>` : ''}
            <div class="foot">¡Gracias por tu compra!</div>
        </div>`;
        $('#modal-recibo').classList.remove('hidden');
    }

    /* ------------------ Dashboard ------------------ */

    async function cargarResumen() {
        try {
            const data = await api('/pos/api/resumen/');
            const k = data.kpis;
            $('#kpis').innerHTML = `
                <div class="kpi accent"><span>Facturación de hoy</span><strong>${money(k.facturacion_hoy)}</strong><small>Ventas cobradas</small></div>
                <div class="kpi"><span>Ventas de hoy</span><strong>${k.ventas_hoy}</strong><small>Comprobantes emitidos</small></div>
                <div class="kpi"><span>Margen bruto</span><strong>${money(k.margen_hoy)}</strong><small>Sobre ventas de hoy</small></div>
                <div class="kpi"><span>Saldo en caja</span><strong>${money(k.saldo_caja)}</strong><small>Ingresos menos egresos</small></div>`;

            const alertas = data.alertas || [];
            $('#alertas-count').textContent = alertas.length;
            $('#lista-alertas').innerHTML = alertas.length ? alertas.map((a) => `<div class="alert-row">
                <span class="badge ${a.stock <= 0 ? 'danger' : 'warn'}">${a.stock}</span>
                <span class="alert-name">${esc(a.producto)}<br /><span class="muted">${esc(a.color)} / ${esc(a.talle)}</span></span>
            </div>`).join('') : '<div class="empty-state">No hay alertas de stock.</div>';

            $('#tabla-ventas tbody').innerHTML = (data.ventas_recientes || []).map((v) => `<tr>
                <td>${esc(v.numero)}</td><td>${esc(v.fecha)}</td><td>${esc(v.tipo)}</td>
                <td><span class="badge ${v.estado === 'COBRADA' ? 'ok' : 'warn'}">${esc(v.estado)}</span></td>
                <td>${money(v.total)}</td>
            </tr>`).join('') || '<tr><td colspan="5" class="empty-state">Sin ventas registradas.</td></tr>';
        } catch (err) { toast(err.message, 'error'); }
    }

    /* ------------------ Inventario ------------------ */

    function renderInventario() {
        const q = norm($('#inv-buscar').value);
        const soloCriticos = $('#inv-solo-criticos').checked;
        const lista = state.productos.filter((p) => {
            if (q && !norm(p.nombre + ' ' + p.codigo).includes(q)) return false;
            if (soloCriticos && p.stock > 2) return false;
            return true;
        });
        $('#tabla-inventario tbody').innerHTML = lista.map((p) => {
            const buenas = p.variantes.filter((v) => v.stock > 0).length;
            const cls = p.stock <= 0 ? 'danger' : (p.stock <= 2 ? 'warn' : 'ok');
            return `<tr>
                <td>${esc(p.codigo || '—')}</td><td>${esc(p.nombre)}</td>
                <td>${esc(p.categoria || '—')}</td><td>${money(p.precio)}</td>
                <td>${buenas} de ${p.variantes.length}</td>
                <td><span class="badge ${cls}">${p.stock}</span></td>
            </tr>`;
        }).join('') || '<tr><td colspan="6" class="empty-state">Sin resultados.</td></tr>';
    }

    /* ------------------ Caja ------------------ */

    async function cargarCaja() {
        try {
            const data = await api('/pos/api/caja/');
            $('#caja-saldo').textContent = money(data.saldo);
            $('#tabla-caja tbody').innerHTML = (data.movimientos || []).map((m) => `<tr>
                <td>${esc(m.fecha)}</td>
                <td><span class="badge ${m.tipo === 'INGRESO' ? 'ok' : 'danger'}">${esc(m.tipo)}</span></td>
                <td>${esc(m.concepto)}</td><td>${esc(m.medio_pago)}</td>
                <td>${money(m.monto)}</td>
            </tr>`).join('') || '<tr><td colspan="5" class="empty-state">Sin movimientos.</td></tr>';
        } catch (err) { toast(err.message, 'error'); }
    }

    async function registrarCaja(event) {
        event.preventDefault();
        const payload = {
            tipo: $('#caja-tipo').value,
            concepto: $('#caja-concepto').value,
            medio_pago: $('#caja-medio').value,
            monto: $('#caja-monto').value,
        };
        try {
            await api('/pos/api/caja/registrar/', { method: 'POST', body: JSON.stringify(payload) });
            $('#caja-concepto').value = '';
            $('#caja-monto').value = '';
            await cargarCaja();
            toast('Movimiento registrado.', 'ok');
        } catch (err) { toast(err.message, 'error'); }
    }

    /* ------------------ Navegación y eventos ------------------ */

    const TITULOS = {
        pos: ['Punto de venta', 'Vendé en segundos. Los datos se guardan en el servidor.'],
        inventario: ['Inventario', 'Stock y variantes en tiempo real.'],
        dashboard: ['Dashboard', 'Lo que pasó hoy en tu negocio.'],
        caja: ['Caja y finanzas', 'Ingresos, egresos y saldo disponible.'],
    };

    function setTab(tab) {
        if (!TITULOS[tab]) return;
        $$('.nav-item').forEach((b) => b.classList.toggle('active', b.dataset.tab === tab));
        $$('.view').forEach((v) => v.classList.toggle('active', v.id === 'view-' + tab));
        $('#page-title').textContent = TITULOS[tab][0];
        $('#page-subtitle').textContent = TITULOS[tab][1];
        if (tab === 'dashboard') cargarResumen();
        if (tab === 'caja') cargarCaja();
        if (tab === 'inventario') renderInventario();
    }

    function bindEventos() {
        $$('.nav-item').forEach((b) => b.addEventListener('click', () => setTab(b.dataset.tab)));

        $('#chips-categorias').addEventListener('click', (e) => {
            const chip = e.target.closest('.chip');
            if (!chip) return;
            state.categoria = chip.dataset.cat;
            renderCategorias($$('.chip').map((c) => c.dataset.cat).filter((c) => c));
            renderProductos();
        });

        $('#buscar').addEventListener('input', (e) => {
            state.busqueda = e.target.value;
            renderProductos();
        });
        $('#buscar').addEventListener('keydown', (e) => {
            if (e.key !== 'Enter') return;
            e.preventDefault();
            const q = norm(state.busqueda);
            if (!q) return;
            const exactos = state.productos.filter((p) => norm(p.codigo) === q || norm(p.nombre) === q);
            const visibles = state.productos.filter((p) => norm(p.nombre + ' ' + p.codigo).includes(q));
            const elegido = exactos[0] || (visibles.length === 1 ? visibles[0] : null);
            if (elegido) {
                abrirProducto(elegido.id);
                state.busqueda = '';
                $('#buscar').value = '';
                renderProductos();
            } else {
                toast(visibles.length ? `${visibles.length} coincidencias · elegí una` : 'Sin coincidencias', 'info');
            }
        });

        $('#grid-productos').addEventListener('click', (e) => {
            const card = e.target.closest('.product-card');
            if (card) abrirProducto(Number(card.dataset.id));
        });

        $('#modal-variantes').addEventListener('click', (e) => {
            const btn = e.target.closest('.variante');
            if (!btn || btn.disabled) return;
            state.varianteId = Number(btn.dataset.id);
            renderVariantes(state.modalProducto);
        });
        $('#modal-agregar').addEventListener('click', () => {
            const variante = state.modalProducto.variantes.find((v) => v.stock_id === state.varianteId);
            if (!variante) { toast('Elegí una variante.', 'error'); return; }
            agregarItem(state.modalProducto, variante, $('#modal-cantidad').value);
            $('#modal-producto').classList.add('hidden');
        });

        $$('[data-close-modal]').forEach((b) => b.addEventListener('click', () => {
            $('#' + b.dataset.closeModal).classList.add('hidden');
        }));
        $$('.modal-backdrop').forEach((backdrop) => backdrop.addEventListener('click', (e) => {
            if (e.target === backdrop) backdrop.classList.add('hidden');
        }));

        $('#cart-lines').addEventListener('click', (e) => {
            const btn = e.target.closest('button[data-act]');
            if (!btn) return;
            const delta = btn.dataset.act === 'inc' ? 1 : (btn.dataset.act === 'dec' ? -1 : 0);
            cambiarCantidad(btn.dataset.key, delta || -999999);
        });

        $('#descuento').addEventListener('input', calcular);
        $('#recibido').addEventListener('input', calcular);
        $('#btn-cobrar').addEventListener('click', () => cobrar('COBRADA'));
        $('#btn-suspender').addEventListener('click', () => cobrar('SUSPENDIDA'));
        $('#btn-limpiar').addEventListener('click', () => { state.cart = []; renderCart(); });
        $('#btn-recargar').addEventListener('click', cargarCatalogo);

        $('#inv-buscar').addEventListener('input', renderInventario);
        $('#inv-solo-criticos').addEventListener('change', renderInventario);

        $('#btn-recargar-caja').addEventListener('click', cargarCaja);
        $('#form-caja').addEventListener('submit', registrarCaja);
        $('#btn-imprimir').addEventListener('click', () => window.print());

        $('#btn-tema').addEventListener('click', () => {
            const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
            document.documentElement.dataset.theme = next;
            localStorage.setItem('pos-theme', next);
        });

        document.addEventListener('keydown', (e) => {
            if (e.ctrlKey && e.key === 'Enter') { e.preventDefault(); cobrar('COBRADA'); return; }
            if (e.key === 'Escape') {
                $$('.modal-backdrop').forEach((m) => m.classList.add('hidden'));
                return;
            }
            const enCampo = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName);
            if (e.key === '/' && !enCampo) { e.preventDefault(); $('#buscar').focus(); return; }
            const teclas = { F1: 'pos', F2: 'inventario', F3: 'dashboard', F4: 'caja' };
            if (teclas[e.key]) { e.preventDefault(); setTab(teclas[e.key]); }
        });
    }

    function init() {
        const tema = localStorage.getItem('pos-theme');
        if (tema) document.documentElement.dataset.theme = tema;

        $('#tipo-comprobante').innerHTML = optionsHtml(CFG.tipos);
        $('#medio-pago').innerHTML = optionsHtml(CFG.medios);
        $('#caja-medio').innerHTML = optionsHtml(CFG.medios);
        if (CFG.usuario && CFG.usuario.nombre) {
            $('#user-chip').textContent = CFG.usuario.nombre;
        }
        bindEventos();
        renderCart();
        cargarCatalogo();
    }

    init();
})();
