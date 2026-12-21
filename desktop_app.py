"""
Aplicación de escritorio nativa para Windows (sin servidor HTTP).
ERP Comercial Carlo Magno: Dashboard Gerencial, POS, Inventario, Caja y Sincronización Web.
"""
import os
import sys
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

BASE_DIR = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ecommerce.settings')

import django
django.setup()

from django.core.management import call_command
try:
    call_command('migrate', '--noinput', verbosity=0)
except Exception:
    pass

import requests
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from productos.erp_services import registrar_venta_pos
from productos.models import (
    Color,
    Cliente,
    MovimientoCaja,
    MovimientoStock,
    Producto,
    ProductoStock,
    Talle,
    Venta,
    RubroCaja,
)

try:
    import customtkinter as ctk
    ctk.set_appearance_mode('light')
    ctk.set_default_color_theme('blue')
    HAS_CTK = True
except ImportError:
    HAS_CTK = False

REMOTE_URL = os.environ.get('SYNC_REMOTE_URL', '').rstrip('/')
SYNC_TOKEN = os.environ.get('SYNC_API_TOKEN', 'cm-sync-dev-token')
SYNC_INTERVAL = int(os.environ.get('SYNC_INTERVAL_SECONDS', '30'))


def sync_once():
    """Envía movimientos locales pendientes y descarga movimientos web nuevos."""
    if not REMOTE_URL:
        return 'Sin URL remota configurada (modo solo local)'
    headers = {'Authorization': f'Bearer {SYNC_TOKEN}', 'Content-Type': 'application/json'}

    pendientes = list(MovimientoStock.objects.filter(origen='local', sincronizado=False)[:100])
    if pendientes:
        payload = {
            'movimientos': [
                {
                    'external_id': str(m.external_id),
                    'producto_codigo': m.producto_codigo,
                    'color_nombre': m.color_nombre,
                    'talle_abbr': m.talle_abbr,
                    'delta': m.delta,
                    'motivo': m.motivo,
                    'origen': 'local',
                }
                for m in pendientes
            ]
        }
        resp = requests.post(f'{REMOTE_URL}/api/sync/push/', json=payload, headers=headers, timeout=8)
        if resp.ok:
            data = resp.json()
            done_ids = set(data.get('aplicados', []) + data.get('omitidos', []))
            MovimientoStock.objects.filter(external_id__in=done_ids).update(sincronizado=True)

    last_web = MovimientoStock.objects.filter(origen='web').order_by('-created_at').first()
    params = {'since': last_web.created_at.isoformat()} if last_web else {}
    resp = requests.get(f'{REMOTE_URL}/api/sync/pull/', params=params, headers=headers, timeout=8)
    if resp.ok:
        movs = resp.json().get('movimientos', [])
        with transaction.atomic():
            for mov in movs:
                ext_id = mov.get('external_id')
                if not ext_id or MovimientoStock.objects.filter(external_id=ext_id).exists():
                    continue
                codigo = (mov.get('producto_codigo') or '').strip()
                color_nombre = (mov.get('color_nombre') or '').strip()
                talle_abbr = (mov.get('talle_abbr') or '').strip()
                delta = int(mov.get('delta') or 0)
                producto = Producto.objects.filter(codigo=codigo).first()
                if producto and delta != 0:
                    color = Color.objects.filter(nombre__iexact=color_nombre).first() if color_nombre else None
                    talle = Talle.objects.filter(abbreviation__iexact=talle_abbr).first() if talle_abbr else None
                    if color and talle:
                        stock_obj, _ = ProductoStock.objects.get_or_create(
                            producto=producto, color=color, talle=talle, defaults={'stock': 0}
                        )
                        stock_obj.stock = max(0, stock_obj.stock + delta)
                        stock_obj.save(update_fields=['stock'])
                MovimientoStock.objects.create(
                    external_id=ext_id,
                    producto_codigo=codigo,
                    color_nombre=color_nombre,
                    talle_abbr=talle_abbr,
                    delta=delta,
                    motivo=(mov.get('motivo') or '')[:120],
                    origen='web',
                    sincronizado=True,
                )
    return 'Sincronizado OK'


BaseWindow = ctk.CTk if HAS_CTK else tk.Tk


class CarloMagnoERP(BaseWindow):
    def __init__(self):
        super().__init__()
        self.title('Carlo Magno — ERP Comercial & Gerencial')
        self.geometry('1280x780')
        if not HAS_CTK:
            self.configure(bg='#f1f5f9')

        self.pos_cart = []
        self._style_treeview()
        self._build_layout()
        self.show_view('pos')
        self.refresh_sync_status()
        threading.Thread(target=self._sync_loop, daemon=True).start()

    def _style_treeview(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('Treeview', rowheight=28, font=('Segoe UI', 10), background='#ffffff', fieldbackground='#ffffff')
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'), background='#e2e8f0', foreground='#0f172a')
        style.map('Treeview', background=[('selected', '#2563eb')], foreground=[('selected', '#ffffff')])

    def _build_layout(self):
        # Sidebar izquierdo
        self.sidebar = tk.Frame(self, bg='#0f172a', width=220)
        self.sidebar.pack(side='left', fill='y')
        self.sidebar.pack_propagate(False)

        tk.Label(self.sidebar, text='CARLO MAGNO', fg='#ffffff', bg='#0f172a',
                 font=('Segoe UI', 14, 'bold')).pack(pady=(20, 4))
        tk.Label(self.sidebar, text='ERP & BI Gerencial', fg='#94a3b8', bg='#0f172a',
                 font=('Segoe UI', 9)).pack(pady=(0, 20))

        for section, items in [
            ('OPERACIONES', [
                ('pos', '🧾  Punto de Venta'),
                ('inventario', '📦  Inventario'),
            ]),
            ('GERENCIA', [
                ('dashboard', '📊  Dashboard Gerencial'),
            ]),
            ('ADMINISTRACIÓN', [
                ('caja', '💰  Caja y Finanzas'),
            ]),
        ]:
            tk.Label(self.sidebar, text=section, fg='#64748b', bg='#0f172a',
                     font=('Segoe UI', 8, 'bold'), anchor='w').pack(fill='x', padx=14, pady=(10, 2))
            for key, label in items:
                tk.Button(
                    self.sidebar, text=label, anchor='w', padx=14, pady=8,
                    bg='#1e293b', fg='#e2e8f0', activebackground='#2563eb', activeforeground='#ffffff',
                    relief='flat', font=('Segoe UI', 10), command=lambda k=key: self.show_view(k)
                ).pack(fill='x', padx=10, pady=2)

        self.sync_label = tk.Label(self.sidebar, text='Pendientes: 0', fg='#94a3b8', bg='#0f172a', font=('Segoe UI', 9))
        self.sync_label.pack(side='bottom', pady=(0, 12))
        tk.Button(
            self.sidebar, text='🔄 Sincronizar Web', command=self.manual_sync,
            bg='#10b981', fg='white', relief='flat', padx=10, pady=8, font=('Segoe UI', 10, 'bold')
        ).pack(side='bottom', fill='x', padx=12, pady=8)

        # Contenedor principal
        self.main_area = tk.Frame(self, bg='#f1f5f9')
        self.main_area.pack(side='right', fill='both', expand=True)

        self.views = {}
        self._build_dashboard_view()
        self._build_pos_view()
        self._build_inventario_view()
        self._build_caja_view()

    def show_view(self, name):
        for v in self.views.values():
            v.pack_forget()
        self.views[name].pack(fill='both', expand=True, padx=20, pady=16)
        if name == 'dashboard':
            self.refresh_dashboard()
        elif name == 'inventario':
            self.load_inventory()
        elif name == 'caja':
            self.refresh_caja()

    # ---------------- 01. DASHBOARD GERENCIAL ----------------
    def _build_dashboard_view(self):
        frame = tk.Frame(self.main_area, bg='#f1f5f9')
        self.views['dashboard'] = frame

        tk.Label(frame, text='Dashboard Gerencial', bg='#f1f5f9', fg='#0f172a',
                 font=('Segoe UI', 18, 'bold')).pack(anchor='w', pady=(0, 12))

        kpi_row = tk.Frame(frame, bg='#f1f5f9')
        kpi_row.pack(fill='x', pady=(0, 16))
        self.kpi_labels = {}
        for idx, (key, title, color) in enumerate([
            ('facturacion', 'Facturación Total', '#2563eb'),
            ('margen', 'Margen Bruto', '#10b981'),
            ('ventas', 'Ventas Realizadas', '#7c3aed'),
            ('caja', 'Caja Disponible', '#0f766e'),
        ]):
            card = tk.Frame(kpi_row, bg='#ffffff', highlightbackground='#cbd5e1', highlightthickness=1, padx=16, pady=14)
            card.grid(row=0, column=idx, sticky='nsew', padx=6)
            kpi_row.columnconfigure(idx, weight=1)
            tk.Label(card, text=title, bg='#ffffff', fg='#64748b', font=('Segoe UI', 10)).pack(anchor='w')
            lbl = tk.Label(card, text='$0', bg='#ffffff', fg=color, font=('Segoe UI', 18, 'bold'))
            lbl.pack(anchor='w', pady=(4, 0))
            self.kpi_labels[key] = lbl

        tk.Label(frame, text='Alertas y Recomendaciones Automáticas', bg='#f1f5f9', fg='#0f172a',
                 font=('Segoe UI', 13, 'bold')).pack(anchor='w', pady=(4, 8))
        self.alerts_box = tk.Listbox(frame, font=('Segoe UI', 10), bg='#ffffff', height=14, relief='flat',
                                     highlightbackground='#cbd5e1', highlightthickness=1)
        self.alerts_box.pack(fill='both', expand=True)

    def refresh_dashboard(self):
        agg = Venta.objects.exclude(tipo_comprobante='PRESUPUESTO').aggregate(
            total=Sum('total'), margen=Sum('margen_bruto')
        )
        total_v = agg['total'] or Decimal('0')
        margen_v = agg['margen'] or Decimal('0')
        count_v = Venta.objects.exclude(tipo_comprobante='PRESUPUESTO').count()

        ingresos = MovimientoCaja.objects.filter(tipo='INGRESO').aggregate(s=Sum('monto'))['s'] or Decimal('0')
        egresos = MovimientoCaja.objects.filter(tipo='EGRESO').aggregate(s=Sum('monto'))['s'] or Decimal('0')
        caja_neta = ingresos - egresos

        self.kpi_labels['facturacion'].config(text=f'${total_v:,.2f}')
        self.kpi_labels['margen'].config(text=f'${margen_v:,.2f}')
        self.kpi_labels['ventas'].config(text=str(count_v))
        self.kpi_labels['caja'].config(text=f'${caja_neta:,.2f}')

        self.alerts_box.delete(0, 'end')
        low_stock = ProductoStock.objects.select_related('producto', 'color', 'talle').filter(stock__lte=2)[:15]
        for s in low_stock:
            self.alerts_box.insert('end', f'⚠ Stock crítico: {s.producto.nombre} ({s.color.nombre} / {s.talle}) — quedan {s.stock} u.')

        hace_60 = timezone.now() - timedelta(days=60)
        inmovilizados = Producto.objects.filter(esta_activo=True).exclude(ventaitem__venta__fecha__gte=hace_60)[:10]
        for p in inmovilizados:
            self.alerts_box.insert('end', f'📉 Sin ventas en 60 días: {p.codigo} — {p.nombre}')

        if self.alerts_box.size() == 0:
            self.alerts_box.insert('end', '✅ Sin alertas críticas por el momento.')

    # ---------------- 02. PUNTO DE VENTA (POS 70/30) ----------------
    def _build_pos_view(self):
        frame = tk.Frame(self.main_area, bg='#f1f5f9')
        self.views['pos'] = frame

        header = tk.Frame(frame, bg='#f1f5f9')
        header.pack(fill='x', pady=(0, 8))
        tk.Label(header, text='PUNTO DE VENTA', bg='#f1f5f9', fg='#0f172a',
                 font=('Segoe UI', 18, 'bold')).pack(side='left')
        tk.Label(header, text='Caja abierta  ·  Sucursal principal  ·  Venta Interna', bg='#f1f5f9', fg='#64748b',
                 font=('Segoe UI', 10)).pack(side='right', pady=6)

        body = tk.Frame(frame, bg='#f1f5f9')
        body.pack(fill='both', expand=True)
        body.columnconfigure(0, weight=7)
        body.columnconfigure(1, weight=3)
        body.rowconfigure(0, weight=1)

        # Izquierda (70%): búsqueda + stock disponible + tabla de productos
        left = tk.Frame(body, bg='#f1f5f9')
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 10))

        search_card = tk.Frame(left, bg='#ffffff', padx=12, pady=10, highlightbackground='#cbd5e1', highlightthickness=1)
        search_card.pack(fill='x', pady=(0, 10))

        tk.Label(search_card, text='Escanear código o buscar:', bg='#ffffff', font=('Segoe UI', 9, 'bold')).grid(row=0, column=0, sticky='w')
        self.pos_search_var = tk.StringVar()
        e = tk.Entry(search_card, textvariable=self.pos_search_var, width=26, font=('Segoe UI', 10))
        e.grid(row=1, column=0, padx=(0, 6), pady=4)
        e.bind('<Return>', lambda *_: self.pos_add_by_search())
        e.bind('<KeyRelease>', lambda *_: self._update_pos_stock_hint())

        colors = [c.nombre for c in Color.objects.all().order_by('nombre')]
        talles = [t.abbreviation or t.nombre for t in Talle.objects.all().order_by('nombre')]

        tk.Label(search_card, text='Color:', bg='#ffffff', font=('Segoe UI', 9)).grid(row=0, column=1, sticky='w')
        self.pos_color_cb = ttk.Combobox(search_card, values=colors, state='readonly', width=15)
        self.pos_color_cb.grid(row=1, column=1, padx=4)
        self.pos_color_cb.bind('<<ComboboxSelected>>', lambda *_: self._update_pos_stock_hint())

        tk.Label(search_card, text='Talle:', bg='#ffffff', font=('Segoe UI', 9)).grid(row=0, column=2, sticky='w')
        self.pos_talle_cb = ttk.Combobox(search_card, values=talles, state='readonly', width=9)
        self.pos_talle_cb.grid(row=1, column=2, padx=4)
        self.pos_talle_cb.bind('<<ComboboxSelected>>', lambda *_: self._update_pos_stock_hint())

        tk.Label(search_card, text='Cant:', bg='#ffffff', font=('Segoe UI', 9)).grid(row=0, column=3, sticky='w')
        self.pos_qty_var = tk.StringVar(value='1')
        tk.Entry(search_card, textvariable=self.pos_qty_var, width=5, font=('Segoe UI', 10)).grid(row=1, column=3, padx=4)

        tk.Button(search_card, text='+ Agregar', command=self.pos_add_by_search,
                  bg='#2563eb', fg='white', relief='flat', padx=12, pady=5).grid(row=1, column=4, padx=6)

        self.pos_stock_hint = tk.Label(search_card, text='Stock disponible: -', bg='#ffffff', fg='#0f766e', font=('Segoe UI', 9, 'bold'))
        self.pos_stock_hint.grid(row=2, column=0, columnspan=5, sticky='w', pady=(4, 0))

        self.pos_tree = ttk.Treeview(left, columns=('codigo', 'producto', 'var', 'cant', 'precio', 'sub'), show='headings')
        for c, t, w in [
            ('codigo', 'Código', 95), ('producto', 'Producto', 260), ('var', 'Color / Talle', 140),
            ('cant', 'Cant.', 60), ('precio', 'P. Unit ($)', 95), ('sub', 'Subtotal ($)', 105)
        ]:
            self.pos_tree.heading(c, text=t)
            self.pos_tree.column(c, width=w, anchor='w' if c == 'producto' else 'center')
        self.pos_tree.pack(fill='both', expand=True)

        # Derecha (30%): cliente, comprobante, pagos combinados, vuelto y resumen
        right = tk.Frame(body, bg='#ffffff', padx=14, pady=14, highlightbackground='#cbd5e1', highlightthickness=1)
        right.grid(row=0, column=1, sticky='nsew')

        tk.Label(right, text='Comprobante y Cobro', bg='#ffffff', fg='#0f172a', font=('Segoe UI', 12, 'bold')).pack(anchor='w', pady=(0, 8))

        tk.Label(right, text='Tipo de Comprobante:', bg='#ffffff', font=('Segoe UI', 9)).pack(anchor='w')
        self.pos_tipo_cb = ttk.Combobox(right, values=['TICKET', 'FACTURA_INT', 'PRESUPUESTO'], state='readonly')
        self.pos_tipo_cb.set('TICKET')
        self.pos_tipo_cb.pack(fill='x', pady=(2, 8))

        tk.Label(right, text='Medio de Pago Principal:', bg='#ffffff', font=('Segoe UI', 9)).pack(anchor='w')
        self.pos_pago_cb = ttk.Combobox(
            right,
            values=['EFECTIVO', 'TRANSFERENCIA', 'CTA_CTE', 'MIXTO'],
            state='readonly',
        )
        self.pos_pago_cb.set('EFECTIVO')
        self.pos_pago_cb.pack(fill='x', pady=(2, 8))
        self.pos_pago_cb.bind('<<ComboboxSelected>>', lambda *_: self._update_vuelto())

        tk.Label(right, text='Cliente (para cuenta corriente):', bg='#ffffff', font=('Segoe UI', 9)).pack(anchor='w')
        self.pos_clientes = list(Cliente.objects.order_by('apellidos', 'nombre'))
        self.pos_clientes_by_label = {
            f'{cliente.apellidos}, {cliente.nombre}': cliente
            for cliente in self.pos_clientes
        }
        self.pos_cliente_cb = ttk.Combobox(
            right,
            values=list(self.pos_clientes_by_label),
            state='readonly',
        )
        self.pos_cliente_cb.pack(fill='x', pady=(2, 8))

        tk.Label(right, text='Descuento ($):', bg='#ffffff', font=('Segoe UI', 9)).pack(anchor='w')
        self.pos_desc_var = tk.StringVar(value='0')
        self.pos_desc_var.trace_add('write', lambda *_: self._render_pos_cart())
        tk.Entry(right, textvariable=self.pos_desc_var).pack(fill='x', pady=(2, 8))

        self.pos_recibido_label = tk.Label(
            right,
            text='Importe Recibido ($):',
            bg='#ffffff',
            font=('Segoe UI', 9),
        )
        self.pos_recibido_label.pack(anchor='w')
        self.pos_recibido_var = tk.StringVar(value='0')
        self.pos_recibido_var.trace_add('write', lambda *_: self._update_vuelto())
        tk.Entry(right, textvariable=self.pos_recibido_var).pack(fill='x', pady=(2, 4))

        self.pos_vuelto_lbl = tk.Label(right, text='Vuelto: $0.00', bg='#ffffff', fg='#0f766e', font=('Segoe UI', 10, 'bold'))
        self.pos_vuelto_lbl.pack(anchor='w', pady=(0, 10))

        self.pos_total_lbl = tk.Label(right, text='TOTAL: $0.00', bg='#ffffff', fg='#0f172a', font=('Segoe UI', 16, 'bold'))
        self.pos_total_lbl.pack(anchor='w', pady=(8, 12))

        tk.Button(right, text='✅ Cobrar venta', command=lambda: self.pos_checkout('COBRADA'),
                  bg='#10b981', fg='white', relief='flat', pady=10, font=('Segoe UI', 11, 'bold')).pack(fill='x', pady=4)
        tk.Button(right, text='⏸ Suspender venta', command=lambda: self.pos_checkout('SUSPENDIDA'),
                  bg='#f59e0b', fg='white', relief='flat', pady=8, font=('Segoe UI', 10, 'bold')).pack(fill='x', pady=4)
        tk.Button(right, text='Limpiar carrito', command=self.pos_clear,
                  bg='#64748b', fg='white', relief='flat', pady=6).pack(fill='x', pady=4)

    def _update_pos_stock_hint(self):
        q = self.pos_search_var.get().strip()
        if not q:
            self.pos_stock_hint.config(text='Stock disponible: -')
            return
        p = Producto.objects.filter(Q(codigo__iexact=q) | Q(nombre__icontains=q)).first()
        if not p:
            self.pos_stock_hint.config(text='Stock disponible: producto no encontrado')
            return
        color_name = self.pos_color_cb.get().strip()
        talle_abbr = self.pos_talle_cb.get().strip()
        qs = p.stock_items.all()
        if color_name:
            qs = qs.filter(color__nombre=color_name)
        if talle_abbr:
            qs = qs.filter(Q(talle__abbreviation=talle_abbr) | Q(talle__nombre=talle_abbr))
        total = sum(s.stock for s in qs)
        self.pos_stock_hint.config(text=f'Stock disponible ({p.nombre}): {total} unidades')

    def _update_vuelto(self):
        try:
            total = sum(i['subtotal'] for i in self.pos_cart) - Decimal(self.pos_desc_var.get() or '0')
            total = max(Decimal('0'), total)
            recibido = Decimal(self.pos_recibido_var.get() or '0')
            medio = self.pos_pago_cb.get()
            if medio == 'MIXTO':
                saldo = max(Decimal('0'), total - recibido)
                self.pos_recibido_label.config(text='Efectivo aplicado ($):')
                self.pos_vuelto_lbl.config(text=f'A cuenta corriente: ${saldo:,.2f}')
            elif medio == 'CTA_CTE':
                self.pos_recibido_label.config(text='Importe recibido ($):')
                self.pos_vuelto_lbl.config(text=f'A cuenta corriente: ${total:,.2f}')
            else:
                self.pos_recibido_label.config(text='Importe Recibido ($):')
                vuelto = max(Decimal('0'), recibido - total)
                self.pos_vuelto_lbl.config(text=f'Veuelto: ${vuelto:,.2f}')
        except Exception:
            self.pos_vuelto_lbl.config(text='Vuelto: $0.00')

    def pos_add_by_search(self):
        q = self.pos_search_var.get().strip()
        if not q:
            return
        p = Producto.objects.filter(Q(codigo__iexact=q) | Q(nombre__icontains=q)).first()
        if not p:
            messagebox.showwarning('No encontrado', f'No se encontró producto con "{q}".')
            return
        try:
            qty = int(self.pos_qty_var.get())
            if qty <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror('Error', 'Cantidad inválida.')
            return

        color_name = self.pos_color_cb.get().strip()
        talle_abbr = self.pos_talle_cb.get().strip()
        color = Color.objects.filter(nombre=color_name).first() if color_name else None
        talle = Talle.objects.filter(Q(abbreviation=talle_abbr) | Q(nombre=talle_abbr)).first() if talle_abbr else None

        self.pos_cart.append({
            'producto_id': p.id,
            'codigo': p.codigo or '',
            'nombre': p.nombre,
            'color_id': color.id if color else None,
            'talle_id': talle.id if talle else None,
            'var': f'{color.nombre if color else "-"} / {talle_abbr or "-"}',
            'cantidad': qty,
            'precio_unitario': p.precio,
            'subtotal': p.precio * qty,
        })
        self.pos_search_var.set('')
        self._render_pos_cart()

    def _render_pos_cart(self):
        self.pos_tree.delete(*self.pos_tree.get_children())
        total = Decimal('0')
        for idx, item in enumerate(self.pos_cart):
            total += item['subtotal']
            self.pos_tree.insert('', 'end', iid=str(idx), values=(
                item['codigo'], item['nombre'], item['var'], item['cantidad'], f"{item['precio_unitario']:.2f}", f"{item['subtotal']:.2f}"
            ))
        self.pos_total_lbl.config(text=f'TOTAL: ${total:,.2f}')

    def pos_clear(self):
        self.pos_cart.clear()
        self._render_pos_cart()

    def pos_checkout(self, estado='COBRADA'):
        if not self.pos_cart:
            messagebox.showwarning('POS', 'Agregá al menos un producto.')
            return
        cliente = None
        medio_pago = self.pos_pago_cb.get()
        if medio_pago in {'CTA_CTE', 'MIXTO'}:
            cliente = self.pos_clientes_by_label.get(self.pos_cliente_cb.get())
            if not cliente:
                messagebox.showerror('POS', 'Seleccioná un cliente para cargar la venta a cuenta corriente.')
                return
        pagos = None
        if medio_pago == 'MIXTO':
            total = sum(item['subtotal'] for item in self.pos_cart) - Decimal(
                self.pos_desc_var.get() or '0'
            )
            total = max(Decimal('0'), total)
            try:
                efectivo = Decimal(self.pos_recibido_var.get() or '0')
            except InvalidOperation:
                messagebox.showerror('POS', 'Ingresá un importe válido para el efectivo.')
                return
            if not efectivo.is_finite() or efectivo <= 0 or efectivo >= total:
                messagebox.showerror(
                    'POS',
                    'En pago mixto, el efectivo debe ser mayor que cero y menor al total.',
                )
                return
            pagos = [
                {'medio_pago': 'EFECTIVO', 'monto': efectivo},
                {'medio_pago': 'CTA_CTE', 'monto': total - efectivo},
            ]
        try:
            venta = registrar_venta_pos(
                self.pos_cart,
                tipo_comprobante=self.pos_tipo_cb.get(),
                medio_pago=medio_pago,
                descuento=Decimal(self.pos_desc_var.get() or '0'),
                cliente=cliente,
                estado=estado,
                pagos=pagos,
            )
        except (ValueError, InvalidOperation) as exc:
            messagebox.showerror('Error al registrar venta', str(exc))
            return
        self.pos_clear()
        self.refresh_sync_status()
        if estado == 'SUSPENDIDA':
            messagebox.showinfo('Venta Suspendida', f'Operación {venta.numero} guardada como SUSPENDIDA.')
        else:
            messagebox.showinfo('Venta Registrada', f'Comprobante {venta.numero}\nTotal: ${venta.total:,.2f}\nMargen bruto: ${venta.margen_bruto:,.2f}')

    # ---------------- 03. INVENTARIO ----------------
    def _build_inventario_view(self):
        frame = tk.Frame(self.main_area, bg='#f1f5f9')
        self.views['inventario'] = frame

        tk.Label(frame, text='Inventario y Stock', bg='#f1f5f9', fg='#0f172a',
                 font=('Segoe UI', 18, 'bold')).pack(anchor='w', pady=(0, 10))

        self.inv_search_var = tk.StringVar()
        self.inv_search_var.trace_add('write', lambda *_: self.load_inventory())
        tk.Entry(frame, textvariable=self.inv_search_var, width=42, font=('Segoe UI', 10)).pack(anchor='w', pady=(0, 8))

        self.inv_tree = ttk.Treeview(frame, columns=('codigo', 'nombre', 'marca', 'costo', 'precio', 'stock'), show='headings')
        for c, t, w in [
            ('codigo', 'Código', 110), ('nombre', 'Producto', 340), ('marca', 'Marca', 160),
            ('costo', 'Costo ($)', 110), ('precio', 'Precio ($)', 110), ('stock', 'Stock Total', 100)
        ]:
            self.inv_tree.heading(c, text=t)
            self.inv_tree.column(c, width=w, anchor='w' if c in ('nombre', 'marca') else 'center')
        self.inv_tree.pack(fill='both', expand=True)

    def load_inventory(self):
        q = self.inv_search_var.get().strip()
        qs = Producto.objects.select_related('marca').all()
        if q:
            qs = qs.filter(Q(codigo__icontains=q) | Q(nombre__icontains=q) | Q(marca__nombre__icontains=q))
        self.inv_tree.delete(*self.inv_tree.get_children())
        for p in qs[:200]:
            total = sum(s.stock for s in p.stock_items.all())
            self.inv_tree.insert('', 'end', values=(
                p.codigo or '', p.nombre, p.marca.nombre if p.marca else '',
                f'{p.costo_actual:.2f}', f'{p.precio:.2f}', total
            ))

    # ---------------- 04. CAJA Y FINANZAS ----------------
    def _build_caja_view(self):
        frame = tk.Frame(self.main_area, bg='#f1f5f9')
        self.views['caja'] = frame

        tk.Label(frame, text='Caja y Tesorería', bg='#f1f5f9', fg='#0f172a',
                 font=('Segoe UI', 18, 'bold')).pack(anchor='w', pady=(0, 10))

        bar = tk.Frame(frame, bg='#ffffff', padx=12, pady=10, highlightbackground='#cbd5e1', highlightthickness=1)
        bar.pack(fill='x', pady=(0, 10))
        tk.Label(bar, text='Registrar Egreso / Gasto:', bg='#ffffff').pack(side='left')
        self.gasto_desc_var = tk.StringVar()
        tk.Entry(bar, textvariable=self.gasto_desc_var, width=30).pack(side='left', padx=6)
        tk.Label(bar, text='Monto ($):', bg='#ffffff').pack(side='left')
        self.gasto_monto_var = tk.StringVar()
        tk.Entry(bar, textvariable=self.gasto_monto_var, width=10).pack(side='left', padx=6)
        tk.Label(bar, text='Rubro:', bg='#ffffff').pack(side='left')
        self.gasto_rubros = list(
            RubroCaja.objects.filter(tipo='EGRESO').order_by('nombre')
        )
        self.gasto_rubro_cb = ttk.Combobox(
            bar,
            values=[rubro.nombre for rubro in self.gasto_rubros],
            state='readonly',
            width=18,
        )
        self.gasto_rubro_cb.pack(side='left', padx=6)
        tk.Button(bar, text='Registrar Gasto', command=self.add_gasto,
                  bg='#dc2626', fg='white', relief='flat', padx=12, pady=4).pack(side='left', padx=6)

        self.caja_tree = ttk.Treeview(frame, columns=('fecha', 'tipo', 'concepto', 'pago', 'monto'), show='headings')
        for c, t, w in [
            ('fecha', 'Fecha', 150), ('tipo', 'Tipo', 100), ('concepto', 'Concepto', 360),
            ('pago', 'Medio', 120), ('monto', 'Monto ($)', 120)
        ]:
            self.caja_tree.heading(c, text=t)
            self.caja_tree.column(c, width=w, anchor='w' if c == 'concepto' else 'center')
        self.caja_tree.pack(fill='both', expand=True)

    def refresh_caja(self):
        self.caja_tree.delete(*self.caja_tree.get_children())
        for m in MovimientoCaja.objects.all()[:150]:
            self.caja_tree.insert('', 'end', values=(
                m.fecha.strftime('%d/%m/%Y %H:%M'), m.tipo, m.concepto, m.medio_pago, f'{m.monto:,.2f}'
            ))

    def add_gasto(self):
        concepto = self.gasto_desc_var.get().strip()
        try:
            monto = Decimal(self.gasto_monto_var.get())
            if not concepto or monto <= 0:
                raise ValueError
        except Exception:
            messagebox.showerror('Error', 'Ingresá concepto y monto válidos.')
            return
        rubro = next(
            (
                rubro for rubro in self.gasto_rubros
                if rubro.nombre == self.gasto_rubro_cb.get()
            ),
            None,
        )
        if not rubro:
            messagebox.showerror('Error', 'Seleccioná un rubro de egreso.')
            return
        MovimientoCaja.objects.create(
            tipo='EGRESO',
            rubro=rubro,
            concepto=concepto,
            monto=monto,
            medio_pago='EFECTIVO',
        )
        self.gasto_desc_var.set('')
        self.gasto_monto_var.set('')
        self.gasto_rubro_cb.set('')
        self.refresh_caja()

    # ---------------- SYNC ----------------
    def refresh_sync_status(self):
        pending = MovimientoStock.objects.filter(origen='local', sincronizado=False).count()
        self.sync_label.config(text=f'Pendientes: {pending}')

    def manual_sync(self):
        try:
            msg = sync_once()
            self.refresh_sync_status()
            messagebox.showinfo('Sincronización', msg)
        except Exception as exc:
            messagebox.showerror('Error de sincronización', str(exc))

    def _sync_loop(self):
        while True:
            try:
                sync_once()
                self.after(0, self.refresh_sync_status)
            except Exception:
                pass
            time.sleep(SYNC_INTERVAL)


if __name__ == '__main__':
    app = CarloMagnoERP()
    app.mainloop()
