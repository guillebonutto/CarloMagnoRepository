from django.contrib import admin
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import router, transaction
from django.db.models import F
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils.html import format_html
from .forms import IngresoStockPorLectorForm, ProductoForm
from .models import Categoria, Color, CorteCalce, Estilo, Tipo, Talle, Marca, Producto, ProductoStock, ProductoTalleMedida, Cliente, GrupoCliente, Direccion, Carrito, CarritoItem, Pedido, PedidoItem, Cupon, MetaMensual, RegistroVisita

@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'descripcion', 'producto_count']
    search_fields = ['nombre']

    def producto_count(self, obj):
        count = obj.categorias.count()  # ← Corregido
        return format_html(
            '<span style="background: #e3f2fd; padding: 3px 10px; border-radius: 10px; font-weight: bold;">{} productos</span>',  # ← Corregido
            count
        )
    producto_count.short_description = 'Cantidad de productos'  # ← Corregido


@admin.register(Estilo)
class EstiloAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'order', 'esta_activo']
    list_editable = ['order', 'esta_activo']
    search_fields = ['nombre']


@admin.register(CorteCalce)
class CorteCalceAdmin(admin.ModelAdmin):
    list_display = ['corte', 'calce']
    search_fields = ['corte', 'calce']


@admin.register(Tipo)
class TipoAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'order', 'esta_activo']
    list_editable = ['order', 'esta_activo']
    search_fields = ['nombre']


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    list_display = ['color_preview', 'nombre', 'hex_code', 'order', 'producto_count']
    list_editable = ['order']
    search_fields = ['nombre']
    ordering = ['order', 'nombre']
    
    def color_preview(self, obj):
        border = 'border: 1px solid #ccc;' if obj.hex_code in ['#FFFFFF', '#ffffff'] else ''
        return format_html(
            '<div style="width: 40px; height: 40px; background: {}; border-radius: 5px; {}"></div>',
            obj.hex_code, border
        )
    color_preview.short_description = 'Vista previa'
    
    def producto_count(self, obj):
        count = obj.productos.count()
        return f"{count} productos"  # ← Corregido
    producto_count.short_description = 'En productos'  # ← Corregido


@admin.register(Talle)
class TalleAdmin(admin.ModelAdmin):
    list_display = ['abbreviation', 'nombre', 'order', 'producto_count']
    list_editable = ['order']
    search_fields = ['nombre', 'abbreviation']
    ordering = ['order']
    
    def producto_count(self, obj):
        count = obj.productos.count()
        return f"{count} productos"
    producto_count.short_description = 'En productos'  # ← Corregido


@admin.register(Marca)
class MarcaAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'logo_preview', 'website', 'producto_count']
    search_fields = ['nombre']
    readonly_fields = ['logo_preview']
    
    fieldsets = (
        ('Información básica', {
            'fields': ('nombre', 'descripcion')
        }),
        ('Logo', {
            'fields': ('logo', 'logo_preview')
        }),
        ('Sitio web', {
            'fields': ('website',)
        }),
    )
    
    def logo_preview(self, obj):
        if obj.logo:
            return format_html(
                '<img src="{}" style="max-width: 150px; max-height: 150px; border-radius: 10px;" />',
                obj.logo.url
            )
        return "Sin logo"
    logo_preview.short_description = 'Vista previa del logo'
    
    def producto_count(self, obj):
        count = obj.productos.count()
        return format_html(
            '<span style="background: #e8f5e9; padding: 3px 10px; border-radius: 10px; font-weight: bold;">{} productos</span>',  # ← Corregido
            count
        )
    producto_count.short_description = 'Productos'


class ProductoStockInline(admin.TabularInline):  # ← Nombre corregido
    model = ProductoStock
    extra = 3
    fields = ['color', 'talle', 'stock']
    autocomplete_fields = ['color', 'talle']
    

class ProductoTalleMedidaInline(admin.TabularInline):
    model = ProductoTalleMedida
    extra = 0
    fields = ['talle', 'ancho_pecho_cm', 'largo_cm']
    autocomplete_fields = ['talle']


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):  # ← Nombre corregido
    list_display = ['codigo', 'nombre', 'marca', 'categoria', 'corte_calce_display', 'tipo', 'precio', 'esta_activo', 'image_thumbnail', 'colores_display', 'created_at']
    list_filter = ['esta_activo', 'categoria', 'marca', 'corte_calce', 'tipo', 'stock_items__color', 'stock_items__talle', 'created_at']
    search_fields = ['codigo', 'nombre', 'descripcion', 'marca__nombre', 'corte_calce__corte', 'corte_calce__calce', 'tipo__nombre']
    inlines = [ProductoStockInline, ProductoTalleMedidaInline]
    form = ProductoForm
    readonly_fields = ['image_preview', 'created_at', 'updated_at']
    autocomplete_fields = ['marca', 'categoria']

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('corte_calce')

    @admin.display(description='Corte y calce')
    def corte_calce_display(self, obj):
        return obj.corte_calce or '—'

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        form.instance.sync_stock_variants(
            form.cleaned_data['colores'],
            form.cleaned_data['talles'],
        )
    
    fieldsets = (
        ('Información básica', {
            'fields': ('codigo', 'nombre', 'descripcion', 'categoria', 'corte_calce', 'tipo', 'marca', 'precio', 'esta_activo'),
            'description': 'Información principal del producto'  # ← Corregido (debe ser 'description')
        }),
        ('Variantes disponibles', {
            'fields': ('colores', 'talles'),
            'description': 'Se crea una variante por cada combinación de color y talle.'
        }),
        ('Imagen', {
            'fields': ('imagen', 'image_preview'),
            'description': '⚠️ La imagen se redimensionará automáticamente a 450x563px al guardar'  # ← Corregido
        }),
        ('Fechas', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def image_thumbnail(self, obj):
        """Miniatura para la lista de productos"""
        if obj.imagen:  # ← Corregido (era obj.image)
            return format_html(
                '<img src="{}" style="width: 50px; height: 62.5px; object-fit: cover; border-radius: 5px;" />',
                obj.imagen.url  # ← Corregido
            )
        return "❌"
    image_thumbnail.short_description = '🖼️'

    def image_preview(self, obj):
        """Vista previa grande en el formulario"""
        if obj.imagen:  # ← Corregido (era obj.image)
            return format_html(
                '<div style="margin-top: 10px;">'
                '<img src="{}" style="max-width: 450px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.1);" />'
                '<p style="color: #666; margin-top: 10px;">✅ Esta imagen está en formato 450x563px</p>'
                '</div>',
                obj.imagen.url  # ← Corregido
            )
        return '<p style="color: #999;">No hay imagen cargada</p>'
    image_preview.short_description = 'Vista previa actual'
    
    def colores_display(self, obj):
        """Mostrar colores disponibles"""
        colores = Color.objects.filter(
            productostock__producto=obj,
        ).distinct()[:3]
        html = ''
        for color in colores:
            border = 'border: 1px solid #ccc;' if color.hex_code in ['#FFFFFF', '#ffffff'] else ''
            html += f'<span style="display: inline-block; width: 20px; height: 20px; background: {color.hex_code}; border-radius: 50%; margin-right: 3px; {border}"></span>'
        
        total = Color.objects.filter(productostock__producto=obj).distinct().count()
        if total > 3:
            html += f' <small>+{total - 3}</small>'
        
        return format_html(html) if html else '-'
    colores_display.short_description = 'Colores'


@admin.register(ProductoStock)
class ProductoStockAdmin(admin.ModelAdmin):  # ← Nombre corregido
    change_list_template = 'admin/productos/productostock/change_list.html'
    list_display = ['producto', 'color_badge', 'talle_badge', 'stock', 'stock_status']
    list_filter = ['color', 'talle', 'producto__categoria', 'producto__marca']
    search_fields = ['producto__nombre']
    list_editable = ['stock']
    ordering = ['producto', 'color__order', 'talle__order']
    autocomplete_fields = ['producto', 'color', 'talle']

    def get_urls(self):
        custom_urls = [
            path(
                'recepcion/',
                self.admin_site.admin_view(self.recepcion_stock_view),
                name='productos_productostock_recepcion',
            ),
        ]
        return custom_urls + super().get_urls()

    def recepcion_stock_view(self, request):
        if not self.has_change_permission(request):
            raise PermissionDenied

        if request.method == 'POST':
            form = IngresoStockPorLectorForm(request.POST)
            if form.is_valid():
                color = form.cleaned_data['color']
                talle = form.cleaned_data['talle']
                cantidad = form.cleaned_data.get('cantidad') or 1
                request.session['recepcion_stock_color'] = color.pk
                request.session['recepcion_stock_talle'] = talle.pk
                codigo = form.cleaned_data['codigo']
                db = router.db_for_write(ProductoStock)
                producto = Producto.objects.using(db).filter(codigo=codigo).first()

                if producto is None:
                    messages.error(request, f'No se encontró un artículo con el código {codigo}. No se modificó el stock.')
                else:
                    with transaction.atomic(using=db):
                        stock, creado = ProductoStock.objects.using(db).get_or_create(
                            producto=producto,
                            color=color,
                            talle=talle,
                            defaults={'stock': cantidad},
                        )
                        if not creado:
                            ProductoStock.objects.using(db).filter(pk=stock.pk).update(
                                stock=F('stock') + cantidad
                            )
                            stock.refresh_from_db(using=db)
                    producto.sync_active_status_with_stock()
                    messages.success(
                        request,
                        f'{producto.nombre}: stock de {color.nombre}, talle {talle.abbreviation} '
                        f'actualizado a {stock.stock}.',
                    )

                return redirect(reverse('admin:productos_productostock_recepcion'))
        else:
            form = IngresoStockPorLectorForm(initial={
                'color': request.session.get('recepcion_stock_color'),
                'talle': request.session.get('recepcion_stock_talle'),
            })

        context = {
            **self.admin_site.each_context(request),
            'form': form,
            'opts': self.model._meta,
            'title': 'Recepción de stock por lector',
        }
        return render(request, 'admin/productos/productostock/recepcion.html', context)

    def color_badge(self, obj):
        """Mostrar color con badge"""
        border = 'border: 1px solid #ccc;' if obj.color.hex_code in ['#FFFFFF', '#ffffff'] else ''
        return format_html(
            '<span style="display: inline-block; width: 20px; height: 20px; background: {}; border-radius: 3px; vertical-align: middle; {}"></span> {}',
            obj.color.hex_code, border, obj.color.nombre
        )
    color_badge.short_description = 'Color'

    def talle_badge(self, obj):
        """Mostrar talle con badge"""
        return format_html(
            '<span style="background: #e3f2fd; padding: 3px 8px; border-radius: 3px; font-weight: bold;">{}</span>',
            obj.talle.abbreviation
        )
    talle_badge.short_description = 'Talle'

    def stock_status(self, obj):
        """Estado del stock con emoji"""
        if obj.stock == 0:
            return '❌ Sin stock'
        elif obj.stock < 5:
            return '⚠️ Bajo'
        else:
            return '✅ Disponible'
    stock_status.short_description = 'Estado'

@admin.register(GrupoCliente)
class GrupoClienteAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'descuento']

@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ['id', 'nombre', 'apellidos', 'email', 'grupo', 'activado', 'fecha_registro']
    list_filter = ['activado', 'boletin', 'grupo']
    search_fields = ['nombre', 'apellidos', 'email']

@admin.register(Direccion)
class DireccionAdmin(admin.ModelAdmin):
    list_display = ['id', 'cliente', 'ciudad', 'pais', 'es_predeterminada']
    list_filter = ['pais', 'es_predeterminada']

class CarritoItemInline(admin.TabularInline):
    model = CarritoItem
    extra = 0
    readonly_fields = ['agregado', 'get_subtotal_display']
    fields = ['producto', 'color', 'talle', 'cantidad', 'get_subtotal_display', 'agregado']
    
    def get_subtotal_display(self, obj):
        if obj.id:
            return format_html(
                '<strong style="color: #8B0000;">${}</strong>',
                obj.get_subtotal()
            )
        return '-'
    get_subtotal_display.short_description = 'Subtotal'


@admin.register(Carrito)
class CarritoAdmin(admin.ModelAdmin):
    list_display = ['id', 'usuario_display', 'items_count', 'total_display', 'actualizado']
    list_filter = ['creado', 'actualizado']
    search_fields = ['usuario__username', 'usuario__email', 'session_key']
    readonly_fields = ['creado', 'actualizado', 'total_display']
    inlines = [CarritoItemInline]
    
    fieldsets = (
        ('Información del Carrito', {
            'fields': ('usuario', 'session_key')
        }),
        ('Resumen', {
            'fields': ('total_display',)
        }),
        ('Fechas', {
            'fields': ('creado', 'actualizado'),
            'classes': ('collapse',)
        }),
    )
    
    def usuario_display(self, obj):
        if obj.usuario:
            return format_html(
                '<strong>{}</strong>',
                obj.usuario.username
            )
        return format_html(
            '<span style="color: #999;">Invitado ({})</span>',
            obj.session_key[:10] + '...' if obj.session_key else 'N/A'
        )
    usuario_display.short_description = 'Usuario'
    
    def items_count(self, obj):
        count = obj.items.count()
        cantidad = obj.get_cantidad_total()
        return format_html(
            '<span style="background: #e3f2fd; padding: 3px 10px; border-radius: 10px;">{} items ({} productos)</span>',
            count, cantidad
        )
    items_count.short_description = 'Productos'
    
    def total_display(self, obj):
        return format_html(
            '<strong style="font-size: 18px; color: #8B0000;">${}</strong>',
            obj.get_total()
        )
    total_display.short_description = 'Total'


@admin.register(CarritoItem)
class CarritoItemAdmin(admin.ModelAdmin):
    list_display = ['id', 'carrito', 'producto', 'color_badge', 'talle_badge', 'cantidad', 'subtotal_display', 'stock_disponible']
    list_filter = ['color', 'talle', 'agregado']
    search_fields = ['producto__nombre', 'carrito__usuario__username']
    readonly_fields = ['agregado', 'subtotal_display', 'stock_disponible']
    
    def color_badge(self, obj):
        border = 'border: 1px solid #ccc;' if obj.color.hex_code in ['#FFFFFF', '#ffffff'] else ''
        return format_html(
            '<span style="display: inline-block; width: 20px; height: 20px; background: {}; border-radius: 3px; vertical-align: middle; {}"></span> {}',
            obj.color.hex_code, border, obj.color.nombre
        )
    color_badge.short_description = 'Color'
    
    def talle_badge(self, obj):
        return format_html(
            '<span style="background: #e3f2fd; padding: 3px 8px; border-radius: 3px; font-weight: bold;">{}</span>',
            obj.talle.abbreviation
        )
    talle_badge.short_description = 'Talle'
    
    def subtotal_display(self, obj):
        return format_html(
            '<strong style="color: #8B0000;">${}</strong>',
            obj.get_subtotal()
        )
    subtotal_display.short_description = 'Subtotal'
    
    def stock_disponible(self, obj):
        stock = obj.get_stock_disponible()
        if stock == 0:
            return format_html('<span style="color: #f44336;">❌ Sin stock</span>')
        elif stock < 5:
            return format_html('<span style="color: #ff9800;">⚠️ {} unidades</span>', stock)
        else:
            return format_html('<span style="color: #4caf50;">✅ {} unidades</span>', stock)
    stock_disponible.short_description = 'Stock'

# ========== ADMINISTRACIÓN DE VENTAS (NUEVO) ==========

@admin.register(Cupon)
class CuponAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'descuento_porcentaje', 'activo', 'fecha_inicio', 'fecha_fin']
    list_editable = ['activo']
    search_fields = ['codigo']

class PedidoItemInline(admin.TabularInline):
    model = PedidoItem
    extra = 0
    readonly_fields = ['producto', 'color', 'talle', 'cantidad', 'precio_unitario', 'get_subtotal']
    
    def get_subtotal(self, obj):
        return f"${obj.get_subtotal()}"
    get_subtotal.short_description = 'Subtotal'

@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ['id', 'nombre_completo', 'email', 'total', 'estado_pago', 'get_estacion_display', 'fecha_creacion']
    list_filter = ['estado_pago', 'fecha_creacion', 'cupon']
    search_fields = ['nombre_completo', 'email', 'mercadopago_id']
    readonly_fields = ['fecha_creacion', 'get_estacion_display']
    inlines = [PedidoItemInline]
    
    def get_estacion_display(self, obj):
        return obj.get_estacion()
    get_estacion_display.short_description = 'Estación'


@admin.register(MetaMensual)
class MetaMensualAdmin(admin.ModelAdmin):
    list_display = ['año', 'mes', 'meta_ventas', 'meta_pedidos', 'meta_visitas', 'meta_ticket_promedio']
    list_editable = ['meta_ventas', 'meta_pedidos', 'meta_visitas', 'meta_ticket_promedio']
    list_filter = ['año']


@admin.register(RegistroVisita)
class RegistroVisitaAdmin(admin.ModelAdmin):
    list_display = ['fecha', 'visitas', 'carritos_creados']
    list_editable = ['visitas', 'carritos_creados']
    list_filter = ['fecha']


from .models import (
    RubroCaja, Vendedor, MovimientoVendedor, MovimientoCuentaCorriente,
    MovimientoProveedor, PedidoProveedor, VencimientoProveedor, Tarjeta, Promocion
)


@admin.register(RubroCaja)
class RubroCajaAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'tipo']
    list_filter = ['tipo']
    search_fields = ['nombre']


@admin.register(Vendedor)
class VendedorAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'telefono', 'comision', 'activo']
    list_filter = ['activo']
    search_fields = ['nombre']


@admin.register(MovimientoVendedor)
class MovimientoVendedorAdmin(admin.ModelAdmin):
    list_display = ['vendedor', 'venta', 'concepto', 'monto', 'fecha']
    list_filter = ['vendedor', 'fecha']
    search_fields = ['concepto', 'vendedor__nombre']


@admin.register(MovimientoCuentaCorriente)
class MovimientoCuentaCorrienteAdmin(admin.ModelAdmin):
    list_display = ['cliente', 'tipo', 'concepto', 'monto', 'fecha']
    list_filter = ['tipo', 'fecha']
    search_fields = ['cliente__nombre', 'concepto']


@admin.register(MovimientoProveedor)
class MovimientoProveedorAdmin(admin.ModelAdmin):
    list_display = ['proveedor', 'tipo', 'concepto', 'monto', 'fecha']
    list_filter = ['tipo', 'proveedor', 'fecha']
    search_fields = ['proveedor__nombre', 'concepto']


@admin.register(PedidoProveedor)
class PedidoProveedorAdmin(admin.ModelAdmin):
    list_display = ['proveedor', 'estado', 'total', 'fecha']
    list_filter = ['estado', 'fecha']
    search_fields = ['proveedor__nombre', 'notas']


@admin.register(VencimientoProveedor)
class VencimientoProveedorAdmin(admin.ModelAdmin):
    list_display = ['proveedor', 'fecha_venc', 'concepto', 'monto', 'pagado']
    list_filter = ['pagado', 'fecha_venc']
    list_editable = ['pagado']
    search_fields = ['proveedor__nombre', 'concepto']


@admin.register(Tarjeta)
class TarjetaAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'cuotas', 'recargo', 'activo']
    list_filter = ['activo']
    list_editable = ['activo']


@admin.register(Promocion)
class PromocionAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'descuento_pct', 'activa']
    list_filter = ['activa']
    list_editable = ['activa']
