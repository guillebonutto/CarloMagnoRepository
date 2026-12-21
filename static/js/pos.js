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
        rubros: [],
        clientes: [],
        pagosDivididos: [],
        modalProducto: null,
        varianteId: null,
    };
    let cardPaymentBrickController = null;
    let cardPaymentBrickMethod = '';
    let cardPaymentBrickRequestedMethod = '';
    let cardPaymentBrickRequestId = 0;
    let mercadoPagoClient = null;
    let qrPaymentData = null;
    let qrPollTimer = null;
    let qrPaymentReference = '';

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
            const error = new Error(data.error || ('Error del servidor (' + response.status + ')'));
            error.status = response.status;
            throw error;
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
        actualizarFormularioTarjeta();
    }

    function calcular() {
        const subtotal = state.cart.reduce((sum, it) => sum + it.precio * it.cantidad, 0);
        const descuento = Math.max(0, parseFloat($('#descuento').value) || 0);
        const total = Math.max(0, subtotal - descuento);
        const medio = $('#medio-pago').value;
        const campoRecibido = $('#recibido');
        campoRecibido.readOnly = medio !== 'EFECTIVO';
        if (medio !== 'EFECTIVO') {
            campoRecibido.value = medio === 'CTA_CTE' ? '0' : total.toFixed(2);
        }
        const recibido = Math.max(0, parseFloat(campoRecibido.value) || 0);
        const vuelto = recibido > total ? recibido - total : 0;
        $('#subtotal').textContent = money(subtotal);
        $('#total').textContent = money(total);
        $('#vuelto').textContent = money(vuelto);
        if (
            cardPaymentBrickController
            && cardPaymentBrickMethod === medio
            && typeof cardPaymentBrickController.update === 'function'
        ) {
            const updateResult = cardPaymentBrickController.update({ amount: total });
            if (updateResult && typeof updateResult.catch === 'function') {
                updateResult.catch(() => {
                    $('#pos-card-payment-status').hidden = false;
                    $('#pos-card-payment-status').textContent =
                        'No se pudo actualizar el importe. Volvé a cargar el formulario de tarjeta.';
                });
            }
        }
        return { subtotal, descuento, recibido, total, vuelto };
    }

    function actualizarCamposPago() {
        const medio = $('#medio-pago').value;
        const necesitaCliente = medio === 'CTA_CTE'
            || (medio === 'MIXTO' && state.pagosDivididos.some((pago) => pago.medio_pago === 'CTA_CTE'));
        $('#pos-client-picker').hidden = !necesitaCliente;
        $('#pos-split-payment').hidden = medio !== 'MIXTO';
        renderPagosDivididos();
    }

    async function buscarClientes() {
        const query = $('#cliente-pos-buscar').value.trim();
        const data = await api('/pos/api/clientes/?q=' + encodeURIComponent(query));
        state.clientes = data.clientes || [];
        const seleccionado = $('#cliente-pos').value;
        $('#cliente-pos').innerHTML = '<option value="">Seleccionar cliente</option>'
            + optionsHtml(state.clientes.map((cliente) => ({
                value: cliente.external_id,
                label: cliente.nombre + (cliente.email ? ' · ' + cliente.email : ''),
            })));
        if (state.clientes.some((cliente) => cliente.external_id === seleccionado)) {
            $('#cliente-pos').value = seleccionado;
        }
    }

    function renderPagosDivididos() {
        const container = $('#split-payment-lines');
        if (!container) return;
        const total = state.pagosDivididos.reduce((sum, pago) => sum + pago.monto, 0);
        container.innerHTML = state.pagosDivididos.length
            ? state.pagosDivididos.map((pago, index) => `
                <div class="split-payment-line">
                    <span>${esc(pago.medio_pago)} · ${money(pago.monto)}</span>
                    <button type="button" class="btn ghost" data-remove-split="${index}"
                            aria-label="Quitar pago">Quitar</button>
                </div>
            `).join('') + `<strong>Total aplicado: ${money(total)}</strong>`
            : 'Agregá al menos dos medios y distribuí el total de la venta.';
    }

    function agregarPagoDividido() {
        const medio = $('#split-medio').value;
        const importe = $('#split-monto').value.trim();
        const monto = Number(importe);
        if (!/^\d+(?:\.\d{1,2})?$/.test(importe) || !Number.isFinite(monto) || monto <= 0) {
            toast('Ingresá un importe positivo de hasta dos decimales.', 'error');
            return;
        }
        state.pagosDivididos.push({ medio_pago: medio, monto: monto });
        $('#split-monto').value = '';
        actualizarCamposPago();
    }

    function quitarPagoDividido(index) {
        state.pagosDivididos.splice(index, 1);
        actualizarCamposPago();
    }

    /* ------------------ Cobro ------------------ */

    function desmontarCardPaymentBrick() {
        cardPaymentBrickRequestId += 1;
        cardPaymentBrickRequestedMethod = '';
        cardPaymentBrickMethod = '';
        if (cardPaymentBrickController) {
            cardPaymentBrickController.unmount();
            cardPaymentBrickController = null;
        }
        $('#pos-card-payment-brick').replaceChildren();
    }

    async function actualizarFormularioTarjeta() {
        const medio = $('#medio-pago').value;
        const esTarjeta = medio === 'DEBITO' || medio === 'CREDITO';
        const mostrarFormulario = esTarjeta && state.cart.length > 0;
        const container = $('#pos-card-payment-container');
        const botonCobrar = $('#btn-cobrar');
        container.hidden = !mostrarFormulario;
        botonCobrar.hidden = mostrarFormulario;

        if (!mostrarFormulario) {
            desmontarCardPaymentBrick();
            return;
        }
        if (cardPaymentBrickController && cardPaymentBrickMethod === medio) return;
        if (cardPaymentBrickRequestedMethod === medio) return;
        if (cardPaymentBrickController || cardPaymentBrickRequestedMethod) {
            desmontarCardPaymentBrick();
        }

        const status = $('#pos-card-payment-status');
        const publicKey = CFG.mercado_pago_public_key;
        if (!publicKey) {
            status.hidden = false;
            status.textContent = 'Falta configurar la clave pública de Mercado Pago en el servidor.';
            return;
        }
        if (typeof window.MercadoPago !== 'function') {
            status.hidden = false;
            status.textContent = 'No se pudo cargar el formulario de Mercado Pago. Revisá tu conexión.';
            return;
        }

        const requestId = ++cardPaymentBrickRequestId;
        cardPaymentBrickRequestedMethod = medio;
        status.hidden = false;
        status.textContent = 'Cargando formulario de tarjeta…';
        try {
            if (!mercadoPagoClient) mercadoPagoClient = new window.MercadoPago(publicKey);
            const paymentType = medio === 'CREDITO' ? 'credit_card' : 'debit_card';
            const controller = await mercadoPagoClient.bricks().create(
                'cardPayment',
                'pos-card-payment-brick',
                {
                    initialization: { amount: calcular().total },
                    customization: {
                        paymentMethods: {
                            types: { included: [paymentType] },
                        },
                    },
                    callbacks: {
                        onSubmit: ({ formData }) => procesarPagoTarjeta(formData, medio),
                        onError: () => toast('No se pudo validar el formulario de tarjeta.', 'error'),
                    },
                },
            );
            if (
                requestId !== cardPaymentBrickRequestId
                || $('#medio-pago').value !== medio
                || !state.cart.length
            ) {
                controller.unmount();
                return;
            }
            cardPaymentBrickController = controller;
            cardPaymentBrickMethod = medio;
            status.hidden = true;
            calcular();
        } catch (err) {
            if (requestId === cardPaymentBrickRequestId) {
                status.hidden = false;
                status.textContent = 'No se pudo cargar el formulario de tarjeta. Revisá la configuración e intentá de nuevo.';
                toast('No se pudo iniciar el formulario de Mercado Pago.', 'error');
            }
        } finally {
            if (requestId === cardPaymentBrickRequestId) {
                cardPaymentBrickRequestedMethod = '';
            }
        }
    }

    async function procesarPagoTarjeta(cardPayment, medio) {
        const importes = calcular();
        const payload = {
            items: state.cart.map((it) => ({
                producto_id: it.producto_id,
                color_id: it.color_id,
                talle_id: it.talle_id,
                cantidad: it.cantidad,
                precio_unitario: it.precio,
            })),
            tipo_comprobante: $('#tipo-comprobante').value,
            medio_pago: medio,
            descuento: importes.descuento,
            card_payment: cardPayment,
        };
        try {
            const result = await api('/pos/api/mercado-pago/tarjeta/', {
                method: 'POST',
                body: JSON.stringify(payload),
            });
            completarVenta(result);
            return result;
        } catch (err) {
            toast(err.message, 'error');
            throw err;
        }
    }

    function completarVenta(result) {
        if (qrPollTimer) clearTimeout(qrPollTimer);
        qrPollTimer = null;
        qrPaymentReference = '';
        qrPaymentData = null;
        $('#modal-qr-payment').classList.add('hidden');
        mostrarRecibo(result.venta, result.vuelto, result.recibido);
        desmontarCardPaymentBrick();
        state.cart = [];
        state.pagosDivididos = [];
        $('#descuento').value = '0';
        $('#recibido').value = '0';
        sessionStorage.removeItem('pos-mp-cart');
        sessionStorage.removeItem('pos-qr-pending');
        renderCart();
        toast(`${result.venta.numero} registrada por ${money(result.venta.total)}.`, 'ok');
        cargarCatalogo();
        if ($('#view-dashboard').classList.contains('active')) cargarResumen();
    }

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
        const pagosDivididos = state.pagosDivididos.map((pago) => ({
            medio_pago: pago.medio_pago,
            monto: pago.monto,
        }));
        const clienteExternalId = $('#cliente-pos').value;
        if (estado === 'COBRADA' && medio === 'MIXTO') {
            const importe = pagosDivididos.reduce((sum, pago) => sum + pago.monto, 0);
            if (
                pagosDivididos.length < 2
                || Math.round(importe * 100) !== Math.round(importes.total * 100)
            ) {
                toast('Los pagos divididos deben sumar exactamente el total de la venta.', 'error');
                return;
            }
        }
        if (
            estado === 'COBRADA'
            && (medio === 'CTA_CTE' || pagosDivididos.some((pago) => pago.medio_pago === 'CTA_CTE'))
            && !clienteExternalId
        ) {
            toast('Seleccioná un cliente para cargar la cuenta corriente.', 'error');
            return;
        }
        if (estado === 'COBRADA' && (medio === 'DEBITO' || medio === 'CREDITO')) {
            toast('Completá el formulario de tarjeta para confirmar el cobro.', 'info');
            return;
        }
        if (
            estado === 'COBRADA'
            && medio !== 'CTA_CTE'
            && importes.recibido < importes.total
        ) {
            toast('El monto recibido no puede ser menor que el total.', 'error');
            $('#recibido').focus();
            return;
        }

        const payload = {
            items: itemsVenta,
            tipo_comprobante: $('#tipo-comprobante').value,
            medio_pago: medio,
            descuento: importes.descuento,
            recibido: importes.recibido,
            estado: estado,
            cliente_external_id: clienteExternalId || null,
            pagos: medio === 'MIXTO' ? pagosDivididos : undefined,
        };

        const boton = estado === 'COBRADA' ? $('#btn-cobrar') : $('#btn-suspender');
        if (estado === 'COBRADA' && medio === 'MP') {
            boton.disabled = true;
            try {
                const result = await api('/pos/api/mercado-pago/preferencia/', {
                    method: 'POST', body: JSON.stringify(payload),
                });
                sessionStorage.setItem('pos-mp-cart', JSON.stringify({
                    cart: state.cart,
                    descuento: $('#descuento').value,
                }));
                window.location.assign(result.init_point);
            } catch (err) {
                toast(err.message, 'error');
            } finally {
                boton.disabled = false;
            }
            return;
        }
        if (estado === 'COBRADA' && medio === 'QR') {
            boton.disabled = true;
            try {
                const result = await api('/pos/api/mercado-pago/qr/', {
                    method: 'POST', body: JSON.stringify(payload),
                });
                qrPaymentData = {
                    external_reference: result.external_reference,
                    qr_image: result.qr_image,
                    total: result.total,
                    expires_at: result.expires_at,
                    cart: state.cart,
                    descuento: $('#descuento').value,
                };
                sessionStorage.setItem('pos-qr-pending', JSON.stringify(qrPaymentData));
                mostrarPagoQR(qrPaymentData);
            } catch (err) {
                toast(err.message, 'error');
            } finally {
                boton.disabled = false;
            }
            return;
        }

        boton.disabled = true;
        try {
            const result = await api('/pos/api/ventas/', {
                method: 'POST', body: JSON.stringify(payload),
            });
            completarVenta(result);
        } catch (err) {
            toast(err.message, 'error');
        } finally {
            boton.disabled = false;
        }
    }

    function restaurarCarritoMercadoPago() {
        try {
            const saved = JSON.parse(sessionStorage.getItem('pos-mp-cart') || 'null');
            if (!saved || !Array.isArray(saved.cart)) return;
            state.cart = saved.cart;
            $('#descuento').value = saved.descuento || '0';
        } catch (err) {
            sessionStorage.removeItem('pos-mp-cart');
        }
    }

    function restaurarPagoQR() {
        try {
            const saved = JSON.parse(sessionStorage.getItem('pos-qr-pending') || 'null');
            if (!saved || !Array.isArray(saved.cart) || !saved.external_reference) return;
            qrPaymentData = saved;
            state.cart = saved.cart;
            $('#descuento').value = saved.descuento || '0';
            $('#medio-pago').value = 'QR';
        } catch (err) {
            sessionStorage.removeItem('pos-qr-pending');
        }
    }

    function mostrarPagoQR(data) {
        if (qrPollTimer) clearTimeout(qrPollTimer);
        qrPaymentReference = data.external_reference;
        $('#qr-payment-image').src = data.qr_image;
        $('#qr-payment-image').hidden = false;
        $('#qr-payment-amount').textContent = money(data.total);
        $('#qr-payment-status').textContent =
            'Escaneá el código. La venta se registrará cuando Mercado Pago confirme el pago.';
        $('#qr-payment-expires').textContent =
            'Vence: ' + new Date(data.expires_at).toLocaleString('es-AR');
        $('#btn-cerrar-qr').hidden = true;
        $('#modal-qr-payment').classList.remove('hidden');
        consultarEstadoQR(qrPaymentReference);
    }

    async function consultarEstadoQR(reference) {
        if (reference !== qrPaymentReference) return;
        try {
            const result = await api('/pos/api/mercado-pago/qr/confirmar/', {
                method: 'POST',
                body: JSON.stringify({ external_reference: reference }),
            });
            if (result.paid) {
                completarVenta(result);
                return;
            }
            if (!result.pending) {
                qrPaymentReference = '';
                qrPaymentData = null;
                sessionStorage.removeItem('pos-qr-pending');
                $('#qr-payment-image').hidden = true;
                $('#qr-payment-status').textContent = result.message;
                $('#qr-payment-expires').textContent = '';
                $('#btn-cerrar-qr').hidden = false;
                return;
            }
            $('#qr-payment-status').textContent = result.message;
            qrPollTimer = setTimeout(() => consultarEstadoQR(reference), 5000);
        } catch (err) {
            if (err.status && err.status < 500) {
                qrPaymentReference = '';
                qrPaymentData = null;
                sessionStorage.removeItem('pos-qr-pending');
                $('#qr-payment-image').hidden = true;
                $('#qr-payment-status').textContent = err.message;
                $('#qr-payment-expires').textContent = '';
                $('#btn-cerrar-qr').hidden = false;
                return;
            }
            $('#qr-payment-status').textContent =
                'No se pudo consultar el pago. Reintentando automáticamente…';
            qrPollTimer = setTimeout(() => consultarEstadoQR(reference), 5000);
        }
    }

    async function procesarRetornoMercadoPago() {
        const params = new URLSearchParams(window.location.search);
        const externalReference =
            params.get('external_reference') || params.get('mp_reference');
        if (!externalReference) return;

        try {
            const result = await api('/pos/api/mercado-pago/confirmar/', {
                method: 'POST',
                body: JSON.stringify({
                    external_reference: externalReference,
                    payment_id: params.get('payment_id') || params.get('collection_id'),
                    status: params.get('status')
                        || params.get('collection_status')
                        || params.get('mp_status')
                        || 'failure',
                }),
            });
            if (!result.paid) {
                if (!result.pending) {
                    sessionStorage.removeItem('pos-mp-cart');
                    window.history.replaceState({}, '', window.location.pathname);
                }
                toast(result.message, result.pending ? 'info' : 'error');
                return;
            }

            sessionStorage.removeItem('pos-mp-cart');
            window.history.replaceState({}, '', window.location.pathname);
            completarVenta(result);
        } catch (err) {
            toast(err.message, 'error');
        }
    }

    function mostrarRecibo(venta, vuelto, recibido) {
        const pagos = (venta.pagos || []).map((pago) => `
            <div class="line"><span>${esc(pago.medio_pago)}</span><span>${money(pago.monto)}</span></div>
        `).join('');
        const items = state.cart.map((it) => `<div class="line">
            <span>${it.cantidad} × ${esc(it.nombre)}</span><span>${money(it.precio * it.cantidad)}</span>
        </div>`).join('');
        $('#recibo-contenido').innerHTML = `<div class="receipt">
            <div class="head"><strong>CARLO MAGNO</strong><span>Punto de Venta</span></div>
            <div class="line"><span>Comprobante</span><strong>${esc(venta.numero)}</strong></div>
            <div class="line"><span>Fecha</span><span>${new Date().toLocaleString('es-AR')}</span></div>
            <div class="line"><span>Estado</span><span>${esc(venta.estado)}</span></div>
            <div class="line"><span>Medio de pago</span><span>${esc(venta.medio_pago_display)}</span></div>
            ${pagos}
            <div style="border-bottom:1px dashed var(--muted);margin:9px 0"></div>
            ${items}
            <div class="line total"><span>TOTAL</span><span>${money(venta.total)}</span></div>
            ${recibido ? `<div class="line"><span>Recibido</span><span>${money(recibido)}</span></div>` : ''}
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
            state.rubros = data.rubros || [];
            renderRubrosCaja();
            $('#caja-saldo').textContent = money(data.saldo);
            $('#tabla-caja tbody').innerHTML = (data.movimientos || []).map((m) => `<tr>
                <td>${esc(m.fecha)}</td>
                <td><span class="badge ${m.tipo === 'INGRESO' ? 'ok' : 'danger'}">${esc(m.tipo)}</span></td>
                <td>${esc(m.concepto)}</td><td>${esc(m.rubro || '—')}</td><td>${esc(m.medio_pago)}</td>
                <td>${money(m.monto)}</td>
            </tr>`).join('') || '<tr><td colspan="6" class="empty-state">Sin movimientos.</td></tr>';
        } catch (err) { toast(err.message, 'error'); }
    }

    function renderRubrosCaja() {
        const tipo = $('#caja-tipo').value;
        const rubros = state.rubros.filter((rubro) => rubro.tipo === tipo);
        $('#caja-rubro').innerHTML =
            '<option value="">Seleccionar rubro</option>'
            + optionsHtml(rubros.map((rubro) => ({
                value: rubro.external_id,
                label: rubro.nombre,
            })));
    }

    async function registrarCaja(event) {
        event.preventDefault();
        const payload = {
            tipo: $('#caja-tipo').value,
            concepto: $('#caja-concepto').value,
            rubro_id: $('#caja-rubro').value,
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
            if (e.target === backdrop && backdrop.id !== 'modal-qr-payment') {
                backdrop.classList.add('hidden');
            }
        }));

        $('#cart-lines').addEventListener('click', (e) => {
            const btn = e.target.closest('button[data-act]');
            if (!btn) return;
            const delta = btn.dataset.act === 'inc' ? 1 : (btn.dataset.act === 'dec' ? -1 : 0);
            cambiarCantidad(btn.dataset.key, delta || -999999);
        });

        $('#descuento').addEventListener('input', calcular);
        $('#recibido').addEventListener('input', calcular);
        $('#medio-pago').addEventListener('change', () => {
            calcular();
            actualizarFormularioTarjeta();
            actualizarCamposPago();
        });
        $('#cliente-pos-buscar').addEventListener('input', () => {
            buscarClientes().catch((err) => toast(err.message, 'error'));
        });
        $('#btn-add-split-payment').addEventListener('click', agregarPagoDividido);
        $('#split-payment-lines').addEventListener('click', (event) => {
            const button = event.target.closest('[data-remove-split]');
            if (button) quitarPagoDividido(Number(button.dataset.removeSplit));
        });
        $('#btn-cobrar').addEventListener('click', () => cobrar('COBRADA'));
        $('#btn-suspender').addEventListener('click', () => cobrar('SUSPENDIDA'));
        $('#btn-limpiar').addEventListener('click', () => {
            state.cart = [];
            state.pagosDivididos = [];
            renderCart();
            actualizarCamposPago();
        });
        $('#btn-recargar').addEventListener('click', cargarCatalogo);
        $('#btn-cerrar-qr').addEventListener('click', () => {
            $('#modal-qr-payment').classList.add('hidden');
        });

        $('#inv-buscar').addEventListener('input', renderInventario);
        $('#inv-solo-criticos').addEventListener('change', renderInventario);

        $('#btn-recargar-caja').addEventListener('click', cargarCaja);
        $('#form-caja').addEventListener('submit', registrarCaja);
        $('#caja-tipo').addEventListener('change', renderRubrosCaja);
        $('#btn-imprimir').addEventListener('click', () => window.print());

        $('#btn-tema').addEventListener('click', () => {
            const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
            document.documentElement.dataset.theme = next;
            localStorage.setItem('pos-theme', next);
        });

        document.addEventListener('keydown', (e) => {
            if (e.ctrlKey && e.key === 'Enter') { e.preventDefault(); cobrar('COBRADA'); return; }
            if (e.key === 'Escape') {
                $$('.modal-backdrop').forEach((m) => {
                    if (m.id !== 'modal-qr-payment') m.classList.add('hidden');
                });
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
        $('#caja-medio').innerHTML = optionsHtml(CFG.medios.filter((medio) =>
            medio.value !== 'MIXTO' && medio.value !== 'CTA_CTE'
        ));
        if (CFG.usuario && CFG.usuario.nombre) {
            $('#user-chip').textContent = CFG.usuario.nombre;
        }
        restaurarCarritoMercadoPago();
        restaurarPagoQR();
        bindEventos();
        actualizarCamposPago();
        renderCart();
        if (qrPaymentData) mostrarPagoQR(qrPaymentData);
        cargarCatalogo();
        procesarRetornoMercadoPago();
    }

    init();
})();
