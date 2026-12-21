from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login as django_login, authenticate
from django.contrib.auth import logout as django_logout
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError
from django.conf import settings
from django.http import JsonResponse
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST
from django.forms import ModelForm
from django import forms
from productos.models import Producto, Categoria, Color, CorteCalce, Estilo, Tipo, Calce, Marca, Talle, Cliente, Direccion, ProductoStock, Pedido, PedidoItem, Cupon, Carrito, CarritoItem, MetaMensual, RegistroVisita, Venta
from productos.forms import CorteCalceForm, ProductoForm, IngresoStockPorLectorForm
from django.db import connection, router, transaction
from django.db.models import F, Q, Sum, Count, Avg, Value, IntegerField
from django.db.models.functions import Coalesce, ExtractMonth
from django.utils import timezone
from datetime import datetime, time, timedelta
import unicodedata
import json
import math
import uuid
import zipfile
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from django.utils.dateparse import parse_date, parse_datetime
from productos.mercado_pago_service import MercadoPagoService
from productos.erp_services import registrar_pago_cuenta_corriente
from productos.models import (
    DocumentoProveedor,
    DocumentoProveedorItem,
    GrupoCliente,
    MovimientoCaja,
    MovimientoCuentaCorriente,
    MovimientoProveedor,
    MovimientoStock,
    ProductoStock,
    Proveedor,
    ReintegroMercadoPago,
    RubroCaja,
    VentaItem,
    VentaPago,
    VencimientoProveedor,
)
from .xlsx_utils import workbook_response
from requests.exceptions import RequestException

# Formularios
# class ProductForm(ModelForm):
#     class Meta:
#         model = Producto
#         fields = ['nombre', 'descripcion', 'precio', 'categoria', 'marca', 'talle', 'colores', 'imagen']
#         widgets = {
#             'colores': forms.CheckboxSelectMultiple(),
#         }

class CategoryForm(ModelForm):
    class Meta:
        model = Categoria
        fields = ['nombre', 'parent', 'descripcion']

class ColorForm(ModelForm):
    class Meta:
        model = Color
        fields = ['nombre', 'hex_code', 'order']

class MarcaForm(ModelForm):
    class Meta:
        model = Marca
        fields = ['nombre', 'logo', 'website', 'descripcion']

class TalleForm(ModelForm):
    class Meta:
        model = Talle
        fields = ['abbreviation', 'nombre', 'order']

class EstiloForm(ModelForm):
    class Meta:
        model = Estilo
        fields = ['nombre', 'order', 'esta_activo']

class TipoForm(ModelForm):
    class Meta:
        model = Tipo
        fields = ['nombre', 'order', 'esta_activo']

class ClienteForm(ModelForm):
    class Meta:
        model = Cliente
        fields = [
            'tratamiento',
            'nombre',
            'apellidos',
            'email',
            'grupo',
            'ventas_totales',
            'activado',
            'boletin',
            'ofertas_asociados',
            'ultima_visita'
        ]
        widgets = {
            'fecha_registro': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'ultima_visita': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        }

class DireccionForm(ModelForm):
    class Meta:
        model = Direccion
        fields = [
            'cliente',
            'nombre',
            'apellidos',
            'direccion',
            'codigo_postal',
            'ciudad',
            'pais',
            'telefono',
            'es_predeterminada'
        ]

class StockForm(ModelForm):
    class Meta:
        model = ProductoStock
        fields = ['producto', 'color', 'talle', 'stock']


class StockQuantityForm(forms.Form):
    stock = forms.IntegerField(
        min_value=0,
        label='Cantidad de stock',
        widget=forms.NumberInput(attrs={'min': 0, 'step': 1}),
    )


class StockBarcodeForm(forms.Form):
    codigo = forms.CharField(
        max_length=50,
        strip=True,
        label='Código del artículo',
        widget=forms.TextInput(attrs={
            'autofocus': True,
            'autocomplete': 'off',
            'placeholder': 'Escaneá el código del artículo',
            'data-stock-barcode': '',
        }),
    )


# Vista de login
def iniciar_sesion(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        
        if user is not None and user.is_staff:
            django_login(request, user)  # 🔹 usamos la función de Django, no la vista
            messages.success(request, f'¡Bienvenido {user.username}!')
            return redirect('dashboard')
        else:
            return render(request, 'custom_admin/login.html', {'error': 'Credenciales inválidas'})
    
    return render(request, 'custom_admin/login.html')

# Vista de logout
def cerrar_sesion(request):
    django_logout(request)
    messages.success(request, 'Has cerrado sesión correctamente')
    return redirect('login')

@login_required(login_url='login')
def cambiar_contrasena(request):
    if not request.user.is_staff:
        return redirect('inicio')

    form = PasswordChangeForm(
        user=request.user,
        data=request.POST if request.method == 'POST' else None,
    )
    for field in form.fields.values():
        field.widget.attrs['class'] = 'form-control'
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)
        messages.success(request, 'Tu contraseña se actualizó correctamente.')
        return redirect('cambiar_contrasena')

    return render(request, 'custom_admin/cambiar_contrasena.html', {'form': form})

def _estacion_desde_fecha(fecha):
    """Estación del año (Hemisferio Sur) para una fecha."""
    m, d = fecha.month, fecha.day
    if (m == 12 and d >= 21) or m in (1, 2) or (m == 3 and d < 21):
        return 'Verano'
    if (m == 3 and d >= 21) or m in (4, 5) or (m == 6 and d < 21):
        return 'Otoño'
    if (m == 6 and d >= 21) or m in (7, 8) or (m == 9 and d < 21):
        return 'Invierno'
    return 'Primavera'


# Dashboard
@login_required(login_url='login')
def dashboard(request):
    if not request.user.is_staff:
        return redirect('inicio')
    
    now = timezone.now()
    año_actual = now.year
    año_anterior = año_actual - 1

    # Métricas de ventas: una sola consulta en lugar de cuatro.
    metricas = Pedido.objects.filter(estado_pago='pagado').aggregate(
        suma_total=Sum('total'),
        cantidad=Count('id'),
        promedio=Avg('total'),
        con_cupon=Count('id', filter=Q(cupon__isnull=False)),
    )
    ventas_totales = metricas['suma_total'] or 0
    cantidad_pedidos = metricas['cantidad'] or 0
    ticket_promedio = metricas['promedio'] or 0
    pedidos_con_cupon = metricas['con_cupon'] or 0

    # estaciones y ventas mensuales salen de una sola consulta (antes eran dos).
    estaciones = {'Verano': 0, 'Otoño': 0, 'Invierno': 0, 'Primavera': 0}
    ventas_por_mes = {}
    pedidos_pagados = Pedido.objects.filter(estado_pago='pagado').values_list(
        'fecha_creacion', 'total'
    )
    for fecha, total in pedidos_pagados:
        total_float = float(total)
        estaciones[_estacion_desde_fecha(fecha)] += total_float
        if fecha.year in (año_actual, año_anterior):
            clave = (fecha.year, fecha.month)
            ventas_por_mes[clave] = ventas_por_mes.get(clave, 0.0) + total_float

    # 1. Gráfico Forecast: Ventas Reales por mes vs Metas registradas en la tabla MetaMensual
    meses_labels = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']

    forecast_actual = [ventas_por_mes.get((año_actual, m), 0.0) for m in range(1, 13)]

    # 2. Gráfico de Tendencias: Ventas Año Actual vs Ventas Año Anterior
    tendencia_este_año = forecast_actual
    tendencia_año_anterior = [
        ventas_por_mes.get((año_anterior, m), 0.0) for m in range(1, 13)
    ]

    # Contadores y metas compatibles con SQLite y PostgreSQL.
    total_productos = Producto.objects.count()
    total_categories = Categoria.objects.count()
    total_marcas = Marca.objects.count()
    low_stock = (
        Producto.objects.annotate(
            stock_total=Coalesce(
                Sum('stock_items__stock'),
                Value(0),
                output_field=IntegerField(),
            )
        )
        .filter(stock_total__lt=5)
        .count()
    )
    metas_db = {
        meta.mes: float(meta.meta_ventas)
        for meta in MetaMensual.objects.filter(año=año_actual)
    }

    forecast_metas = [metas_db.get(m, 0.0) for m in range(1, 13)]

    context = {
        'today': now,
        'año_actual': año_actual,
        'año_anterior': año_anterior,
        'total_productos': total_productos,
        'total_categories': total_categories,
        'total_marcas': total_marcas,
        'low_stock': low_stock,
        
        # Métricas principales
        'ventas_totales': ventas_totales,
        'cantidad_pedidos': cantidad_pedidos,
        'ticket_promedio': ticket_promedio,
        'pedidos_con_cupon': pedidos_con_cupon,
        'estaciones_data': estaciones,
        
        # Datos para los nuevos gráficos (obtenidos 100% de la base de datos)
        'meses_labels_json': json.dumps(meses_labels),
        'forecast_actual_json': json.dumps(forecast_actual),
        'forecast_metas_json': json.dumps(forecast_metas),
        'tendencia_este_año_json': json.dumps(tendencia_este_año),
        'tendencia_año_anterior_json': json.dumps(tendencia_año_anterior),
        
        'recent_pedidos': Pedido.objects.order_by('-fecha_creacion')[:8],
    }
    return render(request, 'custom_admin/dashboard.html', context)


# Gestión de productos
@login_required(login_url='login')
def productos(request):
    if not request.user.is_staff:
        return redirect('home')
    
    # Obtener parámetros de filtrado y ordenamiento
    sort_by = request.GET.get('sort', 'nombre')
    direction = request.GET.get('direction', 'asc')
    cat_filter = request.GET.get('categoria')
    marca_filter = request.GET.get('marca')
    raw_search_query = request.GET.get('buscar', '').strip()
    codigo_query = request.GET.get('codigo', '').strip()
    search_query = raw_search_query or codigo_query
    
    # Queryset base con stock total por producto (unificado con el producto)
    productos_qs = Producto.objects.select_related(
        'categoria__parent', 'marca', 'estilo', 'corte_calce', 'tipo'
    ).annotate(
        stock_total=Coalesce(Sum('stock_items__stock'), Value(0))
    ).all()
    
    # Aplicar filtros
    if raw_search_query:
        productos_qs = productos_qs.filter(
            Q(codigo__icontains=search_query)
            | Q(nombre__icontains=search_query)
            | Q(marca__nombre__icontains=search_query)
        )
    elif codigo_query:
        productos_qs = productos_qs.filter(codigo__icontains=codigo_query)
    if codigo_query and raw_search_query:
        productos_qs = productos_qs.filter(codigo__icontains=codigo_query)
    if cat_filter and cat_filter.isdigit():
        categoria_ids = {int(cat_filter)}
        pendientes = list(categoria_ids)
        while pendientes:
            subcategorias = set(
                Categoria.objects.filter(parent_id__in=pendientes)
                .values_list('id', flat=True)
            ) - categoria_ids
            categoria_ids.update(subcategorias)
            pendientes = list(subcategorias)
        productos_qs = productos_qs.filter(categoria_id__in=categoria_ids)
    if marca_filter and marca_filter.isdigit():
        productos_qs = productos_qs.filter(marca_id=marca_filter)
    
    # Mapeo de campos para evitar inyección o errores
    sort_map = {
        'nombre': 'nombre',
        'precio': 'precio',
        'categoria': 'categoria__nombre',
        'marca': 'marca__nombre',
        'stock': 'stock_total',
        'fecha': 'created_at'
    }
    
    db_field = sort_map.get(sort_by, 'nombre')
    if direction == 'desc':
        db_field = f'-{db_field}'
        
    productos_qs = productos_qs.order_by(db_field)
    
    page_obj = Paginator(productos_qs, 25).get_page(request.GET.get('page'))
    productos = list(page_obj.object_list)
    pagination_params = request.GET.copy()
    pagination_params.pop('page', None)

    context = {
        'productos': productos,
        'page_obj': page_obj,
        'pagination_query': pagination_params.urlencode(),
        'categorias': Categoria.objects.all().order_by('parent__nombre', 'nombre'),
        'marcas': Marca.objects.all(),
        'current_sort': sort_by,
        'current_direction': direction,
        'current_cat': cat_filter,
        'current_marca': marca_filter,
        'search_query': search_query,
        'codigo_query': codigo_query,
        'expand_product_details': bool(
            (cat_filter and cat_filter.isdigit())
            or (marca_filter and marca_filter.isdigit())
            or search_query
            or codigo_query
        ),
    }
    
    return render(request, 'custom_admin/productos.html', context)

def _stock_matrix_context(
    producto,
    post_data=None,
    stock_items=None,
    selected_colores=None,
    selected_talles=None,
):
    """Matriz de stock (talle x color) de un producto, lista para el template.

    Si se pasa ``post_data`` se usan los valores enviados en el formulario, para
    que los totales reflejen lo que el usuario está editando antes de guardar.
    """
    if stock_items is None:
        stock_items = ProductoStock.objects.filter(
            producto=producto
        ).select_related('color', 'talle')
    stock_items = list(stock_items)
    colores = {}
    talles = {}
    cantidades = {}
    for item in stock_items:
        colores[item.color_id] = item.color
        talles[item.talle_id] = item.talle
        cantidades[(item.talle_id, item.color_id)] = item.stock

    for color in selected_colores or ():
        colores[color.pk] = color
    for talle in selected_talles or ():
        talles[talle.pk] = talle

    colores_list = sorted(colores.values(), key=lambda color: (color.order, color.nombre))
    talles_list = sorted(talles.values(), key=lambda talle: (talle.order, talle.nombre))

    rows = []
    totales_color = {color.id: 0 for color in colores_list}
    stock_total = 0

    for talle in talles_list:
        celdas = []
        total_talle = 0
        for color in colores_list:
            stock = cantidades.get((talle.id, color.id), 0)
            field_name = 'stock_{}_{}'.format(talle.id, color.id)
            stock_value = str(stock)
            if post_data is not None and field_name in post_data:
                valor = str(post_data[field_name]).strip()
                stock_value = valor
                if valor:
                    try:
                        stock = max(0, int(valor))
                    except ValueError:
                        pass
            celdas.append({
                'color': color,
                'stock': stock,
                'stock_value': stock_value,
                'field_name': field_name,
            })
            total_talle += stock
            totales_color[color.id] += stock
        stock_total += total_talle
        rows.append({'talle': talle, 'celdas': celdas, 'total': total_talle})

    return {
        'colores': colores_list,
        'talles': talles_list,
        'rows': rows,
        'totales_color': [totales_color[color.id] for color in colores_list],
        'stock_total': stock_total,
        'variant_count': len(stock_items),
    }


def _validate_stock_matrix_post(post_data, stock_context):
    for row in stock_context['rows']:
        for celda in row['celdas']:
            valor = post_data.get(celda['field_name'])
            if valor is None or not str(valor).strip():
                return 'Completá el stock de cada combinación. Usá 0 si no hay unidades.'
            try:
                cantidad = int(valor)
            except (TypeError, ValueError):
                return 'Ingresá una cantidad entera válida para cada combinación.'
            if cantidad < 0:
                return 'El stock de cada combinación debe ser 0 o mayor.'
    return None


def _guardar_stock_desde_post(request, producto, stock_context):
    """Persiste la matriz de stock editada dentro del formulario de producto."""
    cambios = 0
    with transaction.atomic():
        for row in stock_context['rows']:
            for celda in row['celdas']:
                field_name = celda['field_name']
                if field_name not in request.POST:
                    continue
                valor = str(request.POST[field_name]).strip()
                try:
                    cantidad = max(0, int(valor)) if valor else 0
                except ValueError:
                    continue
                variant, creada = ProductoStock.objects.get_or_create(
                    producto=producto,
                    color_id=celda['color'].id,
                    talle_id=row['talle'].id,
                    defaults={'stock': cantidad},
                )
                if not creada and variant.stock != cantidad:
                    variant.stock = cantidad
                    variant.save(update_fields=['stock'])
                cambios += 1
    return cambios


@login_required(login_url='login')
def agregar_producto(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES)
        if form.is_valid():
            producto = form.save()
            messages.success(
                request,
                '✅ Producto creado exitosamente. Cargá el stock de cada color y talle.',
            )
            return redirect('editar_producto', pk=producto.pk)
        else:
            messages.error(request, '❌ Error al crear el producto. Por favor revisa los datos ingresados.')
    else:
        form = ProductoForm()

    return render(request, 'custom_admin/producto_form.html', {
        'form': form,
        'title': 'Agregar Producto',
        'button_text': 'Agregar Producto',
    })


@login_required(login_url='login')
def editar_producto(request, pk):
    if not request.user.is_staff:
        return redirect('inicio')

    producto = get_object_or_404(Producto, pk=pk)
    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES, instance=producto)
        stock_context = None
        if form.is_valid():
            stock_context = _stock_matrix_context(
                producto,
                post_data=request.POST,
                selected_colores=form.cleaned_data['colores'],
                selected_talles=form.cleaned_data['talles'],
            )
            stock_error = _validate_stock_matrix_post(request.POST, stock_context)
            if stock_error:
                form.add_error(None, stock_error)
            else:
                producto = form.save()
                stock_context = _stock_matrix_context(
                    producto,
                    post_data=request.POST,
                    selected_colores=form.cleaned_data['colores'],
                    selected_talles=form.cleaned_data['talles'],
                )
                _guardar_stock_desde_post(request, producto, stock_context)
                messages.success(request, '✅ Producto y stock actualizados exitosamente')
                return redirect('editar_producto', pk=producto.pk)
        else:
            messages.error(request, '❌ Error al actualizar el producto. Por favor revisa los datos ingresados.')
        if stock_context is None:
            stock_context = _stock_matrix_context(
                producto,
                post_data=request.POST,
                selected_colores=form.cleaned_data.get('colores', ()),
                selected_talles=form.cleaned_data.get('talles', ()),
            )
    else:
        stock_context = _stock_matrix_context(producto)
        form = ProductoForm(
            instance=producto,
            initial={
                'colores': [color.pk for color in stock_context['colores']],
                'talles': [talle.pk for talle in stock_context['talles']],
            },
        )

    context = {
        'form': form,
        'title': 'Editar Producto',
        'button_text': 'Guardar Cambios',
        'producto': producto,
    }
    context.update(stock_context)
    return render(request, 'custom_admin/producto_form.html', context)


@login_required(login_url='login')
def detalle_producto(request, pk):
    if not request.user.is_staff:
        return redirect('home')

    producto = get_object_or_404(
        Producto.objects.select_related(
            'categoria__parent', 'marca', 'estilo', 'corte_calce', 'tipo'
        ),
        pk=pk
    )

    if request.method == 'POST':
        stock_context = _stock_matrix_context(producto, request.POST)
        _guardar_stock_desde_post(request, producto, stock_context)
        messages.success(request, '✅ Stock del producto actualizado')
        return redirect('detalle_producto', pk=pk)

    context = {'producto': producto}
    context.update(_stock_matrix_context(producto))
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(
            request,
            'custom_admin/includes/producto_details_panel.html',
            context,
        )
    return render(request, 'custom_admin/producto_detalle.html', context)


@login_required(login_url='login')
def eliminar_producto(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    producto = get_object_or_404(Producto, pk=pk)
    
    if request.method == 'POST':
        producto.delete()
        messages.success(request, '✅ Producto eliminado exitosamente')
        return redirect('admin_productos')
    
    return render(request, 'custom_admin/confirm_eliminar.html', {
        'object': producto,
        'type': 'producto'
    })

@login_required(login_url='login')
@require_POST
def toggle_producto_status(request, pk):
    if not request.user.is_staff:
        return JsonResponse({'error': 'No autorizado'}, status=403)
    
    producto = get_object_or_404(Producto, pk=pk)
    producto.esta_activo = not producto.esta_activo
    producto.save()
    
    return JsonResponse({
        'status': 'success',
        'is_active': producto.esta_activo
    })

def _get_category_tree():
    categories = list(
        Categoria.objects.annotate(productos_directos=Count('productos'))
        .order_by('nombre')
    )
    children_by_parent = {}
    for category in categories:
        category.children = []
        category.productos_totales = category.productos_directos
        if category.parent_id is not None:
            children_by_parent.setdefault(category.parent_id, []).append(category)

    def count_subtree(category, ancestors=frozenset()):
        if category.pk in ancestors:
            raise ValueError('Se encontró un ciclo en la jerarquía de categorías.')
        descendants = ancestors | {category.pk}
        category.children = children_by_parent.get(category.pk, [])
        category.productos_totales = category.productos_directos + sum(
            count_subtree(child, descendants)
            for child in category.children
        )
        return category.productos_totales

    root_categories = [
        category for category in categories if category.parent_id is None
    ]
    for category in root_categories:
        count_subtree(category)

    return root_categories


# Gestión de categorías
@login_required(login_url='login')
def categorias(request):
    if not request.user.is_staff:
        return redirect('home')

    return render(
        request,
        'custom_admin/categorias.html',
        {'categories': _get_category_tree()},
    )


@login_required(login_url='login')
def detalle_categoria(request, pk):
    if not request.user.is_staff:
        return redirect('home')

    categoria = get_object_or_404(Categoria, pk=pk, parent__isnull=True)
    categoria = next(
        category
        for category in _get_category_tree()
        if category.pk == categoria.pk
    )
    categoria_ids = {categoria.pk}
    pendientes = list(categoria.children)
    while pendientes:
        subcategoria = pendientes.pop()
        if subcategoria.pk in categoria_ids:
            continue
        categoria_ids.add(subcategoria.pk)
        pendientes.extend(subcategoria.children)

    productos_categoria = list(
        Producto.objects.filter(categoria_id__in=categoria_ids)
        .select_related('categoria', 'marca')
        .order_by('nombre')
    )
    productos_por_categoria = {}
    for producto in productos_categoria:
        productos_por_categoria.setdefault(producto.categoria_id, []).append(producto)

    product_groups = []

    def agrupar_productos(category, ancestors=()):
        category_path = (*ancestors, category.nombre)
        productos_directos = productos_por_categoria.get(category.pk, [])
        if productos_directos:
            product_groups.append({
                'nombre': ' / '.join(category_path),
                'productos': productos_directos,
            })
        for child in category.children:
            agrupar_productos(child, category_path)

    agrupar_productos(categoria)

    return render(
        request,
        'custom_admin/categoria_detalle.html',
        {
            'categoria': categoria,
            'productos': productos_categoria,
            'product_groups': product_groups,
        },
    )


@login_required(login_url='login')
def agregar_categoria(request):
    if not request.user.is_staff:
        return redirect('home')
    
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Categoría creada exitosamente')
            return redirect('categorias')
    else:
        form = CategoryForm()
    
    return render(request, 'custom_admin/categoria_form.html', {
        'form': form,
        'title': 'Agregar Categoría',
        'button_text': 'Agregar Categoría'
    })

@login_required(login_url='login')
def editar_categoria(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    categoria = get_object_or_404(Categoria, pk=pk)
    
    if request.method == 'POST':
        form = CategoryForm(request.POST, request.FILES, instance=categoria)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Categoría actualizada exitosamente')
            return redirect('categorias')
    else:
        form = CategoryForm(instance=categoria)
    
    return render(request, 'custom_admin/categoria_form.html', {
        'form': form,
        'title': 'Editar Categoría',
        'button_text': 'Guardar Cambios'
    })

@login_required(login_url='login')
def eliminar_categoria(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    categoria = get_object_or_404(Categoria, pk=pk)
    
    if request.method == 'POST':
        categoria.delete()
        messages.success(request, '✅ Categoría eliminada exitosamente')
        return redirect('categorias')
    
    return render(request, 'custom_admin/confirm_eliminar.html', {
        'object': categoria,
        'type': 'categoría'
    })

def _hex_luminance(hex_code):
    h = (hex_code or '').lstrip('#')
    if len(h) != 6:
        return 999999
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return 0.299 * r + 0.587 * g + 0.114 * b
    except ValueError:
        return 999999


# Gestión de colores
@login_required(login_url='login')
def colores(request):
    if not request.user.is_staff:
        return redirect('home')
    
    colores = sorted(Color.objects.all(), key=lambda c: _hex_luminance(c.hex_code))
    return render(request, 'custom_admin/colores.html', {'colores': colores})

@login_required(login_url='login')
def agregar_color(request):
    if not request.user.is_staff:
        return redirect('home')
    
    if request.method == 'POST':
        form = ColorForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Color creado exitosamente')
            return redirect('colores')
    else:
        form = ColorForm()
    
    return render(request, 'custom_admin/color_form.html', {
        'form': form,
        'title': 'Agregar Color',
        'button_text': 'Agregar Color'
    })

@login_required(login_url='login')
def editar_color(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    color = get_object_or_404(Color, pk=pk)
    
    if request.method == 'POST':
        form = ColorForm(request.POST, request.FILES, instance=color)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Color actualizado exitosamente')
            return redirect('colores')
    else:
        form = ColorForm(instance=color)
    
    return render(request, 'custom_admin/color_form.html', {
        'form': form,
        'title': 'Editar Color',
        'button_text': 'Guardar Cambios'
    })

@login_required(login_url='login')
def eliminar_color(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    color = get_object_or_404(Color, pk=pk)
    
    if request.method == 'POST':
        color.delete()
        messages.success(request, '✅ Color eliminado exitosamente')
        return redirect('colores')
    
    return render(request, 'custom_admin/confirm_eliminar.html', {
        'object': color,
        'type': 'color'
    })
# Gestión de marcas
@login_required(login_url='login')
def marcas(request):
    if not request.user.is_staff:
        return redirect('home')
    
    marcas = Marca.objects.all()
    return render(request, 'custom_admin/marcas.html', {'marcas': marcas})

@login_required(login_url='login')
def agregar_marca(request):
    if not request.user.is_staff:
        return redirect('home')
    
    if request.method == 'POST':
        form = MarcaForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Marca creada exitosamente')
            return redirect('marcas')
    else:
        form = MarcaForm()
    
    return render(request, 'custom_admin/marca_form.html', {
        'form': form,
        'title': 'Agregar Marca',
        'button_text': 'Agregar Marca'
    })

@login_required(login_url='login')
def editar_marca(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    color = get_object_or_404(Marca, pk=pk)
    
    if request.method == 'POST':
        form = MarcaForm(request.POST, request.FILES, instance=color)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Marca actualizada exitosamente')
            return redirect('marcas')
    else:
        form = MarcaForm(instance=color)
    
    return render(request, 'custom_admin/marca_form.html', {
        'form': form,
        'title': 'Editar Marca',
        'button_text': 'Guardar Cambios'
    })

@login_required(login_url='login')
def eliminar_marca(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    marca = get_object_or_404(Marca, pk=pk)
    
    if request.method == 'POST':
        Marca.delete()
        messages.success(request, '✅ Marca eliminada exitosamente')
        return redirect('marcas')
    
    return render(request, 'custom_admin/confirm_eliminar.html', {
        'object': marca,
        'type': 'marca'
    })

# Gestión de Talles
@login_required(login_url='login')
def talles(request):
    if not request.user.is_staff:
        return redirect('home')
    
    talles = Talle.objects.all()
    return render(request, 'custom_admin/talles.html', {'talles': talles})

@login_required(login_url='login')
def agregar_talle(request):
    if not request.user.is_staff:
        return redirect('home')
    
    if request.method == 'POST':
        form = TalleForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Talle creado exitosamente')
            return redirect('talles')
    else:
        form = TalleForm()
    
    return render(request, 'custom_admin/talle_form.html', {
        'form': form,
        'title': 'Agregar Talle',
        'button_text': 'Agregar Talle'
    })

@login_required(login_url='login')
def editar_talle(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    color = get_object_or_404(Talle, pk=pk)
    
    if request.method == 'POST':
        form = TalleForm(request.POST, request.FILES, instance=color)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Talle actualizada exitosamente')
            return redirect('marcas')
    else:
        form = TalleForm(instance=color)
    
    return render(request, 'custom_admin/talle_form.html', {
        'form': form,
        'title': 'Editar Marca',
        'button_text': 'Guardar Cambios'
    })

@login_required(login_url='login')
def eliminar_talle(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    talle = get_object_or_404(Talle, pk=pk)
    
    if request.method == 'POST':
        Talle.delete()
        messages.success(request, '✅ Talle eliminada exitosamente')
        return redirect('talles')
    
    return render(request, 'custom_admin/confirm_eliminar.html', {
        'object': talle,
        'type': 'talle'
    })


@login_required(login_url='login')
def cortes_calces(request):
    if not request.user.is_staff:
        return redirect('home')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'delete':
            combinacion = get_object_or_404(
                CorteCalce,
                pk=request.POST.get('combinacion_id'),
            )
            if combinacion.productos.exists():
                messages.error(
                    request,
                    'No se puede eliminar una combinación asignada a productos.',
                )
            else:
                combinacion.delete()
                messages.success(request, 'Combinación eliminada correctamente.')
            return redirect('cortes_calces')

        if action == 'edit':
            combinacion = get_object_or_404(
                CorteCalce,
                pk=request.POST.get('combinacion_id'),
            )
            form = CorteCalceForm(request.POST, instance=combinacion)
        else:
            form = CorteCalceForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                combinacion = form.save()
                productos = Producto.objects.filter(corte_calce=combinacion)
                for producto in productos:
                    producto.sync_corte_calce_fields()
                    producto.save(
                        update_fields=['calce', 'estilo', 'updated_at'],
                    )
            messages.success(request, 'Combinación guardada correctamente.')
            return redirect('cortes_calces')

        messages.error(
            request,
            '; '.join(
                error
                for errors in form.errors.values()
                for error in errors
            ) or 'No se pudo guardar la combinación.',
        )
        return redirect('cortes_calces')

    return render(request, 'custom_admin/cortes_calces.html', {
        'form': CorteCalceForm(),
        'combinaciones': CorteCalce.objects.annotate(
            productos_count=Count('productos'),
        ),
    })


@login_required(login_url='login')
def estilos(request):
    if not request.user.is_staff:
        return redirect('home')
    return redirect('cortes_calces')


@login_required(login_url='login')
def calces(request):
    if not request.user.is_staff:
        return redirect('home')
    return redirect('cortes_calces')


@login_required(login_url='login')
def agregar_estilo(request):
    if not request.user.is_staff:
        return redirect('home')

    if request.method == 'POST':
        form = EstiloForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Corte creado exitosamente')
            return redirect('cortes_calces')
    else:
        form = EstiloForm()

    return render(request, 'custom_admin/estilo_form.html', {
        'form': form,
        'title': 'Agregar corte',
    })


@login_required(login_url='login')
def editar_estilo(request, pk):
    if not request.user.is_staff:
        return redirect('home')

    estilo = get_object_or_404(Estilo, pk=pk)
    if request.method == 'POST':
        form = EstiloForm(request.POST, instance=estilo)
        if form.is_valid():
            form.save()
            messages.success(request, 'Corte actualizado exitosamente')
            return redirect('cortes_calces')
    else:
        form = EstiloForm(instance=estilo)

    return render(request, 'custom_admin/estilo_form.html', {
        'form': form,
        'title': 'Editar corte',
    })


@login_required(login_url='login')
def eliminar_estilo(request, pk):
    if not request.user.is_staff:
        return redirect('home')

    estilo = get_object_or_404(Estilo, pk=pk)
    if request.method == 'POST':
        estilo.delete()
        messages.success(request, 'Corte eliminado exitosamente')
        return redirect('cortes_calces')

    return render(request, 'custom_admin/confirm_eliminar.html', {
        'object': estilo,
        'type': 'corte',
    })


@login_required(login_url='login')
def tipos(request):
    if not request.user.is_staff:
        return redirect('home')

    fabric_types = Tipo.objects.annotate(productos_count=Count('productos'))
    return render(request, 'custom_admin/tipos.html', {
        'tipos': fabric_types,
    })


@login_required(login_url='login')
def agregar_tipo(request):
    if not request.user.is_staff:
        return redirect('home')

    if request.method == 'POST':
        form = TipoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Tipo de tela creado exitosamente')
            return redirect('tipos')
    else:
        form = TipoForm()

    return render(request, 'custom_admin/tipo_form.html', {
        'form': form,
        'title': 'Agregar tipo de tela',
    })


@login_required(login_url='login')
def editar_tipo(request, pk):
    if not request.user.is_staff:
        return redirect('home')

    tipo = get_object_or_404(Tipo, pk=pk)
    if request.method == 'POST':
        form = TipoForm(request.POST, instance=tipo)
        if form.is_valid():
            form.save()
            messages.success(request, 'Tipo de tela actualizado exitosamente')
            return redirect('tipos')
    else:
        form = TipoForm(instance=tipo)

    return render(request, 'custom_admin/tipo_form.html', {
        'form': form,
        'title': 'Editar tipo de tela',
    })


@login_required(login_url='login')
def eliminar_tipo(request, pk):
    if not request.user.is_staff:
        return redirect('home')

    tipo = get_object_or_404(Tipo, pk=pk)
    if request.method == 'POST':
        tipo.delete()
        messages.success(request, 'Tipo de tela eliminado exitosamente')
        return redirect('tipos')

    return render(request, 'custom_admin/confirm_eliminar.html', {
        'object': tipo,
        'type': 'tipo de tela',
    })


@login_required(login_url='login')
def clientes(request):
    if not request.user.is_staff:
        return redirect('home')
    
    clientes = Cliente.objects.all()
    return render(request, 'custom_admin/clientes.html', {'clientes': clientes})


@login_required(login_url='login')
def clientes_saldos(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        try:
            cliente_id = int(request.POST.get('cliente_id', ''))
            monto = Decimal(request.POST.get('monto', '').replace(',', '.'))
        except (TypeError, ValueError, InvalidOperation):
            messages.error(request, 'Ingresá un cliente y un importe válido.')
            return redirect('clientes_saldos')

        if monto <= 0 or monto.as_tuple().exponent < -2:
            messages.error(request, 'El pago debe ser positivo y tener hasta dos decimales.')
            return redirect('clientes_saldos')

        medio_pago = request.POST.get('medio_pago', 'EFECTIVO').upper()
        if medio_pago not in {'EFECTIVO', 'TRANSFERENCIA'}:
            messages.error(
                request,
                'Este formulario solo admite efectivo o transferencia ya verificada.',
            )
            return redirect('clientes_saldos')
        try:
            external_id = request.POST.get('external_id', '').strip()
            pago_external_id = uuid.UUID(external_id) if external_id else uuid.uuid4()
            cliente = get_object_or_404(Cliente, pk=cliente_id)
            registrar_pago_cuenta_corriente(
                cliente=cliente,
                monto=monto,
                medio_pago=medio_pago,
                concepto=request.POST.get('concepto', '').strip()
                or 'Pago de cuenta corriente',
                external_id=pago_external_id,
            )
        except (ValueError, InvalidOperation) as exc:
            messages.error(request, str(exc))
            return redirect('clientes_saldos')
        messages.success(
            request,
            'Pago registrado en la cuenta corriente y en caja.',
        )
        return redirect('clientes_saldos')

    busqueda = request.GET.get('q', '').strip()
    clientes_query = Cliente.objects.all().order_by('apellidos', 'nombre')
    if busqueda:
        clientes_query = clientes_query.filter(
            Q(nombre__icontains=busqueda)
            | Q(apellidos__icontains=busqueda)
            | Q(email__icontains=busqueda)
        )
    pagina = Paginator(clientes_query, 50).get_page(request.GET.get('page'))
    cliente_ids = [cliente.pk for cliente in pagina.object_list]
    resumen = MovimientoCuentaCorriente.objects.filter(
        cliente_id__in=cliente_ids,
    ).values('cliente_id', 'tipo').annotate(total=Sum('monto'))
    saldos = {}
    for row in resumen:
        saldo = row['total'] if row['tipo'] == 'CARGO' else -row['total']
        saldos[row['cliente_id']] = saldos.get(row['cliente_id'], Decimal('0')) + saldo
    for cliente in pagina.object_list:
        cliente.saldo_actual = saldos.get(cliente.pk, Decimal('0'))
        cliente.pago_external_id = uuid.uuid4()

    return render(request, 'custom_admin/clientes_saldos.html', {
        'pagina': pagina,
        'busqueda': busqueda,
    })


@login_required(login_url='login')
def clientes_importar(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        archivo = request.FILES.get('archivo')
        if not archivo:
            messages.error(request, 'Seleccioná un archivo XLSX.')
        elif archivo.size > 5 * 1024 * 1024:
            messages.error(request, 'El archivo no puede superar los 5 MB.')
        elif not archivo.name.lower().endswith('.xlsx'):
            messages.error(request, 'El formato aceptado es .xlsx.')
        else:
            try:
                libro = load_workbook(archivo, read_only=True, data_only=True)
            except (InvalidFileException, zipfile.BadZipFile):
                messages.error(request, 'El archivo Excel está dañado o no es válido.')
            else:
                hoja = libro.active
                filas = hoja.iter_rows(values_only=True)
                encabezados = next(filas, None)
                encabezados = [
                    str(value or '').strip().lower() for value in (encabezados or [])
                ]
                requeridos = {'nombre', 'apellidos', 'email'}
                if not requeridos.issubset(encabezados):
                    messages.error(
                        request,
                        'El Excel debe incluir las columnas nombre, apellidos y email.',
                    )
                else:
                    importaciones = []
                    errores = []
                    emails_vistos = set()
                    for numero_fila, valores in enumerate(filas, start=2):
                        if not any(value is not None and str(value).strip() for value in valores):
                            continue
                        fila = dict(zip(encabezados, valores))
                        email = str(fila.get('email') or '').strip().lower()
                        if not email:
                            errores.append(f'Fila {numero_fila}: falta el email.')
                            continue
                        if email in emails_vistos:
                            errores.append(f'Fila {numero_fila}: email duplicado ({email}).')
                            continue
                        emails_vistos.add(email)

                        grupo_id = ''
                        grupo_nombre = str(fila.get('grupo') or '').strip()
                        if grupo_nombre:
                            grupo = GrupoCliente.objects.filter(
                                nombre__iexact=grupo_nombre,
                            ).first()
                            if not grupo:
                                errores.append(
                                    f'Fila {numero_fila}: no existe el grupo "{grupo_nombre}".'
                                )
                                continue
                            grupo_id = grupo.pk
                        existente = Cliente.objects.filter(email__iexact=email).first()
                        datos = {
                            'nombre': str(fila.get('nombre') or '').strip(),
                            'apellidos': str(fila.get('apellidos') or '').strip(),
                            'email': email,
                            'tratamiento': str(fila.get('tratamiento') or 'SR').strip().upper(),
                            'grupo': grupo_id,
                            'ventas_totales': (
                                existente.ventas_totales if existente else Decimal('0')
                            ),
                            'activado': str(fila.get('activado') or 'true').strip().lower()
                            not in {'0', 'false', 'no', 'inactivo'},
                            'boletin': str(fila.get('boletin') or '').strip().lower()
                            in {'1', 'true', 'si', 'sí', 'yes'},
                            'ofertas_asociados': str(
                                fila.get('ofertas_asociados') or '',
                            ).strip().lower() in {'1', 'true', 'si', 'sí', 'yes'},
                        }
                        formulario = ClienteForm(datos, instance=existente)
                        if formulario.is_valid():
                            importaciones.append(formulario)
                        else:
                            errores.append(
                                f'Fila {numero_fila}: '
                                + '; '.join(
                                    f'{campo}: {", ".join(mensajes)}'
                                    for campo, mensajes in formulario.errors.items()
                                )
                            )

                    libro.close()
                    if not importaciones and not errores:
                        messages.error(request, 'El Excel no contiene clientes para importar.')
                    elif errores:
                        messages.error(
                            request,
                            'No se importó ningún cliente. Revisá: '
                            + ' | '.join(errores[:5]),
                        )
                    else:
                        with transaction.atomic():
                            for formulario in importaciones:
                                formulario.save()
                        messages.success(
                            request,
                            f'Se importaron o actualizaron {len(importaciones)} clientes.',
                        )

    return render(request, 'custom_admin/clientes_importar.html')


@login_required(login_url='login')
def clientes_exportar(request):
    if not request.user.is_staff:
        return redirect('inicio')

    clientes = Cliente.objects.select_related('grupo').order_by('apellidos', 'nombre')
    return workbook_response(
        'clientes.xlsx',
        [
            'nombre', 'apellidos', 'email', 'tratamiento', 'grupo',
            'activado', 'boletin', 'ofertas_asociados',
        ],
        (
            [
                cliente.nombre,
                cliente.apellidos,
                cliente.email,
                cliente.tratamiento,
                cliente.grupo.nombre if cliente.grupo else '',
                cliente.activado,
                cliente.boletin,
                cliente.ofertas_asociados,
            ]
            for cliente in clientes
        ),
        sheet_name='Clientes',
    )


@login_required(login_url='login')
def agregar_cliente(request):
    if not request.user.is_staff:
        return redirect('home')
    
    if request.method == 'POST':
        form = ClienteForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Cliente creado exitosamente')
            return redirect('clientes')
    else:
        form = ClienteForm()
    
    return render(request, 'custom_admin/cliente_form.html', {
        'form': form,
        'title': 'Agregar Cliente',
        'button_text': 'Agregar Cliente'
    })

@login_required(login_url='login')
def editar_cliente(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    cliente = get_object_or_404(Cliente, pk=pk)
    
    if request.method == 'POST':
        form = ClienteForm(request.POST, request.FILES, instance=cliente)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Cliente actualizada exitosamente')
            return redirect('marcas')
    else:
        form = ClienteForm(instance=cliente)
    
    return render(request, 'custom_admin/cliente_form.html', {
        'form': form,
        'title': 'Editar Cliente',
        'button_text': 'Guardar Cambios'
    })

@login_required(login_url='login')
def eliminar_cliente(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    cliente = get_object_or_404(Cliente, pk=pk)
    
    if request.method == 'POST':
        Cliente.delete()
        messages.success(request, '✅ Cliente eliminada exitosamente')
        return redirect('clientes')
    
    return render(request, 'custom_admin/confirmar_eliminar.html', {
        'object': cliente,
        'type': 'cliente'
    })

@login_required(login_url='login')
def direcciones(request):
    if not request.user.is_staff:
        return redirect('inicio')
    
    direcciones = Direccion.objects.all()
    return render(request, 'custom_admin/direcciones.html', {'direcciones': direcciones})

@login_required(login_url='login')
def agregar_direccion(request):
    if not request.user.is_staff:
        return redirect('inicio')
    
    if request.method == 'POST':
        form = DireccionForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Direccion añadida exitosamente')
            return redirect('direcciones')
    else:
        form = DireccionForm()
    
    return render(request, 'custom_admin/direccion_form.html', {
        'form': form,
        'title': 'Agregar Dirección',
        'button_text': 'Agregar Dirección'
    })

@login_required(login_url='login')
def editar_direccion(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    color = get_object_or_404(Direccion, pk=pk)
    
    if request.method == 'POST':
        form = DireccionForm(request.POST, request.FILES, instance=color)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Talle actualizada exitosamente')
            return redirect('direcciones')
    else:
        form = DireccionForm(instance=color)
    
    return render(request, 'custom_admin/direccion_form.html', {
        'form': form,
        'title': 'Editar Dirección',
        'button_text': 'Guardar Cambios'
    })

@login_required(login_url='login')
def eliminar_direccion(request, pk):
    if not request.user.is_staff:
        return redirect('home')
    
    direccion = get_object_or_404(Direccion, pk=pk)
    
    if request.method == 'POST':
        Direccion.delete()
        messages.success(request, '✅ Direccion eliminada exitosamente')
        return redirect('direcciones')
    
    return render(request, 'custom_admin/direccion.html', {
        'object': direcciones,
        'type': 'direccion'
    })

# Gestión de stock
@login_required(login_url='login')
def stock(request):
    if not request.user.is_staff:
        return redirect('home')

    sort_options = {
        'nombre_asc': (
            'producto__nombre', 'color__nombre', 'talle__order',
            'talle__abbreviation',
        ),
        'nombre_desc': (
            '-producto__nombre', 'color__nombre', 'talle__order',
            'talle__abbreviation',
        ),
        'color_asc': (
            'color__nombre', 'producto__nombre', 'talle__order',
            'talle__abbreviation',
        ),
        'talle_asc': (
            'talle__order', 'talle__abbreviation', 'producto__nombre',
            'color__nombre',
        ),
        'stock_desc': (
            '-stock', 'producto__nombre', 'color__nombre',
            'talle__order', 'talle__abbreviation',
        ),
        'stock_asc': (
            'stock', 'producto__nombre', 'color__nombre',
            'talle__order', 'talle__abbreviation',
        ),
    }
    sort_by = request.GET.get('orden', 'nombre_asc')
    if sort_by not in sort_options:
        sort_by = 'nombre_asc'
    search_query = request.GET.get('buscar', '').strip()

    stock_items = ProductoStock.objects.select_related(
        'producto', 'color', 'talle',
    )
    if search_query:
        stock_items = stock_items.filter(
            Q(producto__nombre__icontains=search_query)
            | Q(producto__codigo__icontains=search_query)
            | Q(color__nombre__icontains=search_query)
            | Q(talle__nombre__icontains=search_query)
            | Q(talle__abbreviation__icontains=search_query)
        )
    total_stock_units = stock_items.aggregate(
        total=Coalesce(
            Sum('stock'),
            Value(0),
            output_field=IntegerField(),
        )
    )['total']
    stock_items = stock_items.order_by(*sort_options[sort_by])

    grouped_items = {}
    for item in stock_items:
        normalized_name = unicodedata.normalize(
            'NFKD', item.producto.nombre,
        )
        first_character = ''.join(
            character
            for character in normalized_name
            if not unicodedata.combining(character)
        )[:1].upper()
        letter = first_character if first_character in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' else '#'
        grouped_items.setdefault(letter, []).append(item)

    letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    letter_groups = [
        {'letter': letter, 'items': grouped_items[letter]}
        for letter in letters
        if letter in grouped_items
    ]
    if '#' in grouped_items:
        letter_groups.append({'letter': '#', 'items': grouped_items['#']})

    return render(
        request,
        'custom_admin/stock.html',
        {
            'letter_groups': letter_groups,
            'alphabet': letters,
            'available_letters': set(grouped_items),
            'search_query': search_query,
            'sort_by': sort_by,
            'total_stock_items': sum(len(group['items']) for group in letter_groups),
            'total_stock_units': total_stock_units,
        },
    )


def _producto_recepcion_data(producto):
    """Datos del producto necesarios por la terminal de recepción de stock."""
    return {
        'id': producto.id,
        'nombre': producto.nombre,
        'codigo': producto.codigo,
        'precio': float(producto.precio),
        'marca_id': producto.marca_id,
        'calce': producto.calce,
        'estilo_id': producto.estilo_id,
        'corte_calce_id': producto.corte_calce_id,
        'corte_calce_label': str(producto.corte_calce) if producto.corte_calce_id else '',
        'tipo_id': producto.tipo_id,
    }


def _stocks_recepcion_data(producto, database='default'):
    return list(
        ProductoStock.objects.using(database)
        .filter(producto=producto)
        .values('id', 'color_id', 'talle_id', 'stock')
    )


@login_required(login_url='login')
def recibir_stock(request):
    if not request.user.is_staff:
        return redirect('home')

    # Consulta JSON asíncrona para buscar producto por código de barras
    if request.method == 'GET' and request.headers.get('x-requested-with') == 'XMLHttpRequest' and 'buscar_codigo' in request.GET:
        codigo = request.GET.get('buscar_codigo', '').strip()
        producto = Producto.objects.filter(codigo=codigo).first()
        if not producto:
            return JsonResponse({'success': False, 'error': f'No se encontró un artículo con el código {codigo}.'})
        
        # Obtener los stocks actuales de las variantes de este producto
        stocks = list(ProductoStock.objects.filter(producto=producto).values('id', 'color_id', 'talle_id', 'stock'))
        return JsonResponse({
            'success': True,
            'producto': _producto_recepcion_data(producto),
            'stocks': stocks,
        })

    if request.method == 'POST':
        form = IngresoStockPorLectorForm(request.POST)
        if form.is_valid():
            color = form.cleaned_data['color']
            talle = form.cleaned_data['talle']
            marca = form.cleaned_data.get('marca')
            calce = form.cleaned_data.get('calce')
            estilo = form.cleaned_data.get('estilo')
            corte_calce = form.cleaned_data.get('corte_calce')
            tipo = form.cleaned_data.get('tipo')
            cantidad = form.cleaned_data.get('cantidad') or 1
            request.session['recepcion_stock_color'] = color.pk
            request.session['recepcion_stock_talle'] = talle.pk
            if 'marca' in request.POST:
                request.session['recepcion_stock_marca'] = marca.pk if marca else ''
            codigo = form.cleaned_data['codigo']
            database = router.db_for_write(ProductoStock)
            producto = Producto.objects.using(database).filter(
                codigo=codigo,
            ).first()

            if producto is None:
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': False,
                        'error': f'No se encontró un artículo con el código {codigo}. No se modificó el stock.'
                    })
                messages.error(
                    request,
                    f'No se encontró un artículo con el código {codigo}. '
                    'No se modificó el stock.',
                )
            else:
                nombre = request.POST.get('nombre')
                if nombre is not None:
                    nombre = nombre.strip()
                    if not nombre or len(nombre) > 200:
                        error = 'El nombre del artículo es obligatorio y no puede superar los 200 caracteres.'
                        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                            return JsonResponse({'success': False, 'error': error}, status=400)
                        messages.error(request, error)
                        return redirect('recibir_stock')

                # Si se enviaron marca, corte o tipo, actualizar el producto
                campos_a_actualizar = []
                if nombre is not None and producto.nombre != nombre:
                    producto.nombre = nombre
                    campos_a_actualizar.append('nombre')
                if 'marca' in request.POST and producto.marca != marca:
                    producto.marca = marca
                    campos_a_actualizar.append('marca')
                if 'corte_calce' in request.POST:
                    if producto.corte_calce_id != getattr(corte_calce, 'pk', None):
                        producto.corte_calce = corte_calce
                        producto.sync_corte_calce_fields()
                        campos_a_actualizar.extend(
                            ['corte_calce', 'calce', 'estilo'],
                        )
                elif 'calce' in request.POST or 'estilo' in request.POST:
                    legacy_calce = calce if 'calce' in request.POST else producto.calce
                    legacy_estilo = estilo if 'estilo' in request.POST else producto.estilo
                    if (
                        producto.calce != legacy_calce
                        or producto.estilo_id != getattr(legacy_estilo, 'pk', None)
                    ):
                        producto.corte_calce, _ = CorteCalce.objects.get_or_create(
                            corte=legacy_estilo.nombre if legacy_estilo else '',
                            calce=legacy_calce or '',
                        )
                        producto.sync_corte_calce_fields()
                        campos_a_actualizar.extend(
                            ['corte_calce', 'calce', 'estilo'],
                        )
                if tipo is not None and producto.tipo != tipo:
                    producto.tipo = tipo
                    campos_a_actualizar.append('tipo')
                if campos_a_actualizar:
                    campos_a_actualizar.append('updated_at')
                    producto.save(update_fields=campos_a_actualizar)

                with transaction.atomic(using=database):
                    stock, creado = ProductoStock.objects.using(
                        database,
                    ).get_or_create(
                        producto=producto,
                        color=color,
                        talle=talle,
                        defaults={'stock': cantidad},
                    )
                    if not creado:
                        ProductoStock.objects.using(database).filter(
                            pk=stock.pk,
                        ).update(stock=F('stock') + cantidad)
                        stock.refresh_from_db(using=database)
                    producto.sync_active_status_with_stock()

                msg = (
                    f'{producto.nombre}: stock de {color.nombre}, talle '
                    f'{talle.abbreviation} actualizado a {stock.stock} (+{cantidad}).'
                )

                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': True,
                        'mensaje': msg,
                        'nuevo_stock': stock.stock,
                        'producto_id': producto.id,
                        'producto_nombre': producto.nombre,
                        'color_id': color.id,
                        'talle_id': talle.id,
                        'producto': _producto_recepcion_data(producto),
                        'stocks': _stocks_recepcion_data(producto, database),
                    })

                messages.success(request, msg)

            return redirect('recibir_stock')
        else:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': False,
                    'error': 'Formulario inválido. Verificá que los datos ingresados sean correctos.'
                })
    else:
        form = IngresoStockPorLectorForm(initial={
            'color': request.session.get('recepcion_stock_color'),
            'talle': request.session.get('recepcion_stock_talle'),
            'marca': request.session.get('recepcion_stock_marca') or None,
            'cantidad': 1,
        })

    return render(
        request,
        'custom_admin/stock_recepcion.html',
        {'form': form},
    )


@login_required(login_url='login')
@require_POST
def api_modificar_stock(request):
    """Aplica correcciones sobre el nombre, atributos y variante detectados.

    No suma stock: corrige el nombre y los atributos del producto, y mueve el
    stock de la variante elegida cuando se cambió el color o el talle por error.
    """
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    form = IngresoStockPorLectorForm(request.POST)
    if not form.is_valid():
        return JsonResponse({
            'success': False,
            'error': 'Formulario inválido. Verificá los datos seleccionados.',
        })

    color = form.cleaned_data['color']
    talle = form.cleaned_data['talle']
    marca = form.cleaned_data.get('marca')
    calce = form.cleaned_data.get('calce')
    estilo = form.cleaned_data.get('estilo')
    corte_calce = form.cleaned_data.get('corte_calce')
    tipo = form.cleaned_data.get('tipo')
    nombre = request.POST.get('nombre')
    if nombre is not None:
        nombre = nombre.strip()
        if not nombre:
            return JsonResponse({
                'success': False,
                'error': 'El nombre del artículo no puede quedar vacío.',
            }, status=400)
        if len(nombre) > 200:
            return JsonResponse({
                'success': False,
                'error': 'El nombre del artículo no puede superar los 200 caracteres.',
            }, status=400)
    codigo = form.cleaned_data['codigo']
    stock_id = request.POST.get('stock_id')

    database = router.db_for_write(ProductoStock)
    producto = Producto.objects.using(database).filter(codigo=codigo).first()
    if producto is None:
        return JsonResponse({
            'success': False,
            'error': f'No se encontró un artículo con el código {codigo}. No se modificó nada.',
        })

    request.session['recepcion_stock_color'] = color.pk
    request.session['recepcion_stock_talle'] = talle.pk
    if 'marca' in request.POST:
        request.session['recepcion_stock_marca'] = marca.pk if marca else ''

    cambios = []

    with transaction.atomic(using=database):
        if nombre is not None and producto.nombre != nombre:
            producto.nombre = nombre
            cambios.append('nombre')
        if 'marca' in request.POST and producto.marca != marca:
            producto.marca = marca
            cambios.append('marca')
        if 'corte_calce' in request.POST:
            if producto.corte_calce_id != getattr(corte_calce, 'pk', None):
                producto.corte_calce = corte_calce
                producto.sync_corte_calce_fields()
                cambios.extend(['corte_calce', 'calce', 'estilo'])
        elif 'calce' in request.POST or 'estilo' in request.POST:
            legacy_calce = calce if 'calce' in request.POST else producto.calce
            legacy_estilo = estilo if 'estilo' in request.POST else producto.estilo
            if (
                producto.calce != legacy_calce
                or producto.estilo_id != getattr(legacy_estilo, 'pk', None)
            ):
                producto.corte_calce, _ = CorteCalce.objects.get_or_create(
                    corte=legacy_estilo.nombre if legacy_estilo else '',
                    calce=legacy_calce or '',
                )
                producto.sync_corte_calce_fields()
                cambios.extend(['corte_calce', 'calce', 'estilo'])
        if tipo is not None and producto.tipo != tipo:
            producto.tipo = tipo
            cambios.append('tipo')
        if cambios:
            cambios.append('updated_at')
            producto.save(update_fields=cambios)

        item = None
        if stock_id:
            item = (
                ProductoStock.objects.using(database)
                .select_for_update()
                .filter(pk=stock_id, producto=producto)
                .first()
            )

        cambio_variante = bool(
            item and (item.color_id != color.pk or item.talle_id != talle.pk)
        )
        if cambio_variante:
            destino = (
                ProductoStock.objects.using(database)
                .select_for_update()
                .filter(producto=producto, color=color, talle=talle)
                .exclude(pk=item.pk)
                .first()
            )
            if destino:
                # La combinación correcta ya existía: unimos el stock y quitamos
                # la variante cargada por error para no duplicar unidades.
                ProductoStock.objects.using(database).filter(pk=destino.pk).update(
                    stock=F('stock') + item.stock,
                )
                item.delete()
            else:
                item.color = color
                item.talle = talle
                item.save(update_fields=['color', 'talle'])
        elif not item:
            # No había variante cargada: dejamos armada la combinación correcta.
            ProductoStock.objects.using(database).get_or_create(
                producto=producto,
                color=color,
                talle=talle,
                defaults={'stock': 0},
            )

        producto.sync_active_status_with_stock()

    descripcion_cambios = []
    if 'marca' in cambios:
        descripcion_cambios.append(f'marca "{marca.nombre if marca else "sin marca"}"')
    if 'nombre' in cambios:
        descripcion_cambios.append('nombre')
    if cambio_variante:
        descripcion_cambios.append(f'color {color.nombre}, talle {talle.abbreviation}')
    if 'corte_calce' in cambios:
        descripcion_cambios.append('corte y calce')
    if 'tipo' in cambios:
        descripcion_cambios.append('tipo de tela')

    msg = f'{producto.nombre}: datos actualizados'
    if descripcion_cambios:
        msg += f' ({", ".join(descripcion_cambios)})'
    msg += '.'

    return JsonResponse({
        'success': True,
        'mensaje': msg,
        'producto': _producto_recepcion_data(producto),
        'stocks': _stocks_recepcion_data(producto, database),
        'color_id': color.pk,
        'talle_id': talle.pk,
    })


@login_required(login_url='login')
@require_POST
def api_actualizar_stock_recepcion(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    codigo = request.POST.get('codigo', '').strip()
    try:
        color_id = int(request.POST.get('color_id', ''))
        cantidades_por_talle = json.loads(request.POST.get('stock_por_talle', ''))
    except (TypeError, ValueError, json.JSONDecodeError):
        return JsonResponse({
            'success': False,
            'error': 'El color y las cantidades por talle son obligatorios.',
        }, status=400)

    if not codigo or not isinstance(cantidades_por_talle, dict) or not cantidades_por_talle:
        return JsonResponse({
            'success': False,
            'error': 'Indicá un artículo, un color y al menos un talle.',
        }, status=400)

    cantidades = {}
    for raw_talle_id, cantidad in cantidades_por_talle.items():
        try:
            talle_id = int(raw_talle_id)
        except (TypeError, ValueError):
            return JsonResponse({
                'success': False,
                'error': 'Se recibió un talle inválido.',
            }, status=400)
        if (
            talle_id <= 0
            or isinstance(cantidad, bool)
            or not isinstance(cantidad, int)
            or cantidad < 0
            or cantidad > 2147483647
        ):
            return JsonResponse({
                'success': False,
                'error': 'Las cantidades deben ser números enteros iguales o mayores a cero.',
            }, status=400)
        cantidades[talle_id] = cantidad

    database = router.db_for_write(ProductoStock)
    producto = Producto.objects.using(database).filter(codigo=codigo).first()
    if producto is None:
        return JsonResponse({
            'success': False,
            'error': f'No se encontró un artículo con el código {codigo}.',
        }, status=404)
    if not Color.objects.using(database).filter(pk=color_id, esta_activo=True).exists():
        return JsonResponse({
            'success': False,
            'error': 'El color seleccionado no está disponible.',
        }, status=400)

    talles = Talle.objects.using(database).filter(
        pk__in=cantidades,
        esta_activo=True,
    ).in_bulk()
    if len(talles) != len(cantidades):
        return JsonResponse({
            'success': False,
            'error': 'Uno o más talles seleccionados no están disponibles.',
        }, status=400)

    with transaction.atomic(using=database):
        producto = (
            Producto.objects.using(database)
            .select_for_update()
            .filter(pk=producto.pk)
            .first()
        )
        if producto is None:
            return JsonResponse({
                'success': False,
                'error': f'No se encontró un artículo con el código {codigo}.',
            }, status=404)
        for talle_id, cantidad in cantidades.items():
            stock, creado = ProductoStock.objects.using(database).get_or_create(
                producto=producto,
                color_id=color_id,
                talle_id=talle_id,
                defaults={'stock': cantidad},
            )
            if not creado and stock.stock != cantidad:
                ProductoStock.objects.using(database).filter(pk=stock.pk).update(
                    stock=cantidad,
                )
        producto.sync_active_status_with_stock()

    return JsonResponse({
        'success': True,
        'mensaje': f'Se actualizaron las cantidades de {producto.nombre} para el color seleccionado.',
        'producto': _producto_recepcion_data(producto),
        'stocks': _stocks_recepcion_data(producto, database),
        'color_id': color_id,
    })


@login_required(login_url='login')
def editar_stock(request, pk):
    if not request.user.is_staff:
        return redirect('home')

    item = get_object_or_404(
        ProductoStock.objects.select_related('producto', 'color', 'talle'),
        pk=pk,
    )
    quantity_form = StockQuantityForm(initial={'stock': item.stock})
    barcode_form = StockBarcodeForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'guardar':
            quantity_form = StockQuantityForm(request.POST)
            if quantity_form.is_valid():
                item.stock = quantity_form.cleaned_data['stock']
                item.save(update_fields=['stock'])
                messages.success(
                    request,
                    f'Stock de {item.producto.nombre} actualizado a {item.stock} unidades.',
                )
                return redirect('editar_stock', pk=item.pk)
        elif action == 'escanear':
            barcode_form = StockBarcodeForm(request.POST)
            if barcode_form.is_valid():
                codigo = barcode_form.cleaned_data['codigo']
                if not item.producto.codigo or codigo != item.producto.codigo:
                    messages.error(
                        request,
                        'El código leído no corresponde a este artículo. No se modificó el stock.',
                    )
                else:
                    with transaction.atomic():
                        ProductoStock.objects.filter(pk=item.pk).update(
                            stock=F('stock') + 1,
                        )
                    item.refresh_from_db()
                    item.producto.sync_active_status_with_stock()
                    quantity_form = StockQuantityForm(initial={'stock': item.stock})
                    messages.success(
                        request,
                        f'{item.producto.nombre}: stock actualizado a {item.stock} unidades.',
                    )
                return redirect('editar_stock', pk=item.pk)
        else:
            messages.error(request, 'No se reconoció la acción solicitada.')

    return render(
        request,
        'custom_admin/stock_editar.html',
        {
            'item': item,
            'quantity_form': quantity_form,
            'barcode_form': barcode_form,
        },
    )


def health_check(request):
    from django.http import HttpResponse
    return HttpResponse("OK", content_type="text/plain")


def _catalog_name_duplicate_error(label, field='nombre'):
    return JsonResponse(
        {
            'success': False,
            'error': f'Ya existe {label} con ese nombre.',
            'field': field,
        },
        status=409,
    )


def _capitalize_catalog_name(value):
    value = value.strip()
    if not value:
        return value
    return value[0].upper() + value[1:]


def _normalize_catalog_name(value):
    normalized = unicodedata.normalize('NFD', value.casefold()).replace(
        'n\u0303',
        'ñ',
    )
    return ''.join(
        character
        for character in normalized
        if unicodedata.category(character) != 'Mn'
    ).strip()


def _catalog_name_exists(model, value, field='nombre'):
    normalized_value = _normalize_catalog_name(value)
    return any(
        _normalize_catalog_name(existing_value) == normalized_value
        for existing_value in model.objects.values_list(field, flat=True)
    )


@login_required(login_url='login')
def api_agregar_color(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    nombre = _capitalize_catalog_name(request.POST.get('nombre', ''))
    hex_code = request.POST.get('hex_code', '').strip() or '#000000'
    order = request.POST.get('order', 0)

    if not nombre:
        return JsonResponse({'success': False, 'error': 'El nombre del color es obligatorio.'})
    if len(nombre) > 50:
        return JsonResponse({'success': False, 'error': 'El nombre del color no puede superar los 50 caracteres.'})

    if _catalog_name_exists(Color, nombre):
        return _catalog_name_duplicate_error('un color')

    try:
        order = int(order) if order else 0
    except (ValueError, TypeError):
        order = 0

    nuevo_color = Color.objects.create(
        nombre=nombre,
        hex_code=hex_code,
        order=order,
        esta_activo=True,
    )
    return JsonResponse({
        'success': True,
        'id': nuevo_color.id,
        'nombre': nuevo_color.nombre,
    })


@login_required(login_url='login')
def api_agregar_marca_recepcion(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    nombre = _capitalize_catalog_name(request.POST.get('nombre', ''))
    if not nombre:
        return JsonResponse({'success': False, 'error': 'El nombre de la marca es obligatorio.'})
    if len(nombre) > 100:
        return JsonResponse({'success': False, 'error': 'El nombre de la marca no puede superar los 100 caracteres.'})

    if _catalog_name_exists(Marca, nombre):
        return _catalog_name_duplicate_error('una marca')
    marca = Marca.objects.create(nombre=nombre)

    return JsonResponse({
        'success': True,
        'id': marca.id,
        'nombre': marca.nombre,
    })


@login_required(login_url='login')
def api_agregar_calce(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    nombre = _capitalize_catalog_name(request.POST.get('nombre', ''))
    if not nombre:
        return JsonResponse({'success': False, 'error': 'El nombre del calce es obligatorio.'})
    if len(nombre) > 100:
        return JsonResponse({'success': False, 'error': 'El nombre del calce no puede superar los 100 caracteres.'})

    standard_calces = {
        _normalize_catalog_name(value) for value, _ in Producto.CALCE_CHOICES
    } | {
        _normalize_catalog_name(label.split(' (', 1)[0])
        for _, label in Producto.CALCE_CHOICES
    }
    if (
        _normalize_catalog_name(nombre) in standard_calces
        or _catalog_name_exists(Calce, nombre)
    ):
        return _catalog_name_duplicate_error('un calce')
    calce = Calce.objects.create(nombre=nombre)

    return JsonResponse({
        'success': True,
        'id': calce.id,
        'nombre': calce.nombre,
        'value': calce.nombre,
    })


@login_required(login_url='login')
def api_agregar_corte_calce(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    corte = _capitalize_catalog_name(request.POST.get('corte', ''))
    calce = _capitalize_catalog_name(request.POST.get('calce', ''))
    if not corte and not calce:
        return JsonResponse({
            'success': False,
            'error': 'Ingresá al menos un corte o un calce.',
        }, status=400)
    if len(corte) > 100 or len(calce) > 100:
        return JsonResponse({
            'success': False,
            'error': 'El corte y el calce admiten hasta 100 caracteres.',
        }, status=400)
    if CorteCalce.objects.filter(
        corte__iexact=corte,
        calce__iexact=calce,
    ).exists():
        return JsonResponse({
            'success': False,
            'error': 'Ya existe esta combinación de corte y calce.',
        }, status=409)

    combinacion = CorteCalce.objects.create(corte=corte, calce=calce)
    return JsonResponse({
        'success': True,
        'id': combinacion.pk,
        'value': combinacion.pk,
        'nombre': str(combinacion),
    })


@login_required(login_url='login')
def api_agregar_talle(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    abbreviation = request.POST.get('abbreviation', '').strip().upper()
    nombre = _capitalize_catalog_name(request.POST.get('nombre', '')) or abbreviation
    order = request.POST.get('order', 0)

    if not abbreviation:
        return JsonResponse({'success': False, 'error': 'La abreviatura del talle es obligatoria (ej: M, L, 42).'})
    if len(abbreviation) > 10 or len(nombre) > 20:
        return JsonResponse({'success': False, 'error': 'La abreviatura admite hasta 10 caracteres y el nombre hasta 20.'})

    if _catalog_name_exists(Talle, abbreviation, field='abbreviation'):
        return _catalog_name_duplicate_error('un talle', field='abbreviation')
    if _catalog_name_exists(Talle, nombre):
        return _catalog_name_duplicate_error('un talle')

    try:
        order = int(order) if order else 0
    except (ValueError, TypeError):
        order = 0

    nuevo_talle = Talle.objects.create(
        abbreviation=abbreviation,
        nombre=nombre,
        order=order,
        esta_activo=True,
    )
    return JsonResponse({
        'success': True,
        'id': nuevo_talle.id,
        'nombre': nuevo_talle.abbreviation,
        'nombre_completo': nuevo_talle.nombre,
    })


@login_required(login_url='login')
def api_crear_producto_rapido(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    codigo = request.POST.get('codigo', '').strip()
    nombre = _capitalize_catalog_name(request.POST.get('nombre', ''))
    precio = request.POST.get('precio', '0').strip()
    descripcion = request.POST.get('descripcion', '').strip() or f'Artículo {nombre}'

    if not codigo:
        return JsonResponse({'success': False, 'error': 'El código de barras es obligatorio.'})
    if not nombre:
        return JsonResponse({'success': False, 'error': 'El nombre del artículo es obligatorio.'})

    estilo_id = request.POST.get('estilo')
    tipo_id = request.POST.get('tipo')
    corte_calce_id = request.POST.get('corte_calce')
    calce = request.POST.get('calce', '').strip()
    combinacion = None
    if corte_calce_id:
        combinacion = CorteCalce.objects.filter(pk=corte_calce_id).first()
        if combinacion is None:
            return JsonResponse({
                'success': False,
                'error': 'La combinación de corte y calce seleccionada no es válida.',
            }, status=400)
    valid_calces = {value for value, _ in Producto.CALCE_CHOICES}
    valid_calces.update(Calce.objects.values_list('nombre', flat=True))
    if calce and calce not in valid_calces:
        return JsonResponse({'success': False, 'error': 'El calce seleccionado no es válido.'})

    try:
        precio_val = float(precio) if precio else 0.0
    except ValueError:
        precio_val = 0.0

    if Producto.objects.filter(codigo=codigo).exists():
        producto = Producto.objects.filter(codigo=codigo).first()
    else:
        estilo = Estilo.objects.filter(pk=estilo_id).first() if estilo_id else None
        if estilo_id and estilo is None:
            return JsonResponse({'success': False, 'error': 'El corte seleccionado no es válido.'}, status=400)
        producto = Producto.objects.create(
            codigo=codigo,
            nombre=nombre,
            precio=precio_val,
            descripcion=descripcion,
            calce=combinacion.calce if combinacion else calce,
            estilo=estilo,
            corte_calce=combinacion,
            tipo_id=tipo_id if tipo_id else None,
            esta_activo=True,
        )
        if combinacion:
            producto.sync_corte_calce_fields()
            producto.save(update_fields=['calce', 'estilo'])
        elif estilo or calce:
            producto.corte_calce, _ = CorteCalce.objects.get_or_create(
                corte=estilo.nombre if estilo else '',
                calce=calce,
            )
            producto.sync_corte_calce_fields()
            producto.save(update_fields=['corte_calce', 'calce', 'estilo'])

    stocks = _stocks_recepcion_data(producto, database='default')
    return JsonResponse({
        'success': True,
        'producto': _producto_recepcion_data(producto),
        'stocks': stocks,
    })


@login_required(login_url='login')
def api_agregar_estilo(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    nombre = _capitalize_catalog_name(request.POST.get('nombre', ''))
    order = request.POST.get('order', 0)

    if not nombre:
        return JsonResponse({'success': False, 'error': 'El nombre del corte es obligatorio.'})
    if len(nombre) > 100:
        return JsonResponse({'success': False, 'error': 'El nombre del corte no puede superar los 100 caracteres.'})

    if _catalog_name_exists(Estilo, nombre):
        return _catalog_name_duplicate_error('un corte')

    try:
        order = int(order) if order else 0
    except (ValueError, TypeError):
        order = 0

    nuevo_estilo = Estilo.objects.create(
        nombre=nombre,
        order=order,
        esta_activo=True,
    )
    return JsonResponse({
        'success': True,
        'id': nuevo_estilo.id,
        'nombre': nuevo_estilo.nombre,
    })


@login_required(login_url='login')
def api_agregar_tipo(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    nombre = _capitalize_catalog_name(request.POST.get('nombre', ''))
    order = request.POST.get('order', 0)

    if not nombre:
        return JsonResponse({'success': False, 'error': 'El tipo de tela es obligatorio.'})
    if len(nombre) > 100:
        return JsonResponse({'success': False, 'error': 'El tipo de tela no puede superar los 100 caracteres.'})

    if _catalog_name_exists(Tipo, nombre):
        return _catalog_name_duplicate_error('un tipo de tela')

    try:
        order = int(order) if order else 0
    except (ValueError, TypeError):
        order = 0

    nuevo_tipo = Tipo.objects.create(
        nombre=nombre,
        order=order,
        esta_activo=True,
    )
    return JsonResponse({
        'success': True,
        'id': nuevo_tipo.id,
        'nombre': nuevo_tipo.nombre,
    })


@login_required(login_url='login')
@login_required(login_url='login')
@require_POST
def api_deshacer_stock(request):
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    try:
        producto_id = int(request.POST.get('producto_id', ''))
        color_id = int(request.POST.get('color_id', ''))
        talle_id = int(request.POST.get('talle_id', ''))
        cantidad = int(request.POST.get('cantidad', ''))
    except (ValueError, TypeError):
        return JsonResponse({
            'success': False,
            'error': 'El producto, la variante y la cantidad deben ser válidos.',
        }, status=400)
    if min(producto_id, color_id, talle_id, cantidad) <= 0:
        return JsonResponse({
            'success': False,
            'error': 'La cantidad a eliminar debe ser mayor a cero.',
        }, status=400)

    database = router.db_for_write(ProductoStock)

    with transaction.atomic(using=database):
        stock_item = (
            ProductoStock.objects.using(database)
            .select_for_update()
            .filter(
                producto_id=producto_id,
                color_id=color_id,
                talle_id=talle_id,
            )
            .first()
        )
        if not stock_item:
            return JsonResponse({
                'success': False,
                'error': 'Variante de stock no encontrada.',
            }, status=404)
        if stock_item.stock < cantidad:
            return JsonResponse({
                'success': False,
                'error': 'No se puede eliminar ese ingreso: ya no hay suficientes unidades disponibles.',
            }, status=409)
        nuevo_stock = stock_item.stock - cantidad
        stock_item.stock = nuevo_stock
        stock_item.save(update_fields=['stock'])
        stock_item.producto.sync_active_status_with_stock()

    stocks = list(
        ProductoStock.objects.using(database).filter(producto_id=producto_id)
        .values('id', 'color_id', 'talle_id', 'stock')
    )
    return JsonResponse({
        'success': True,
        'mensaje': f'Se restaron {cantidad} u. Nuevo stock: {nuevo_stock}.',
        'nuevo_stock': nuevo_stock,
        'stocks': stocks,
    })


def importar_datos_maestros(request):
    if not request.user.is_staff:
        from django.http import HttpResponseForbidden
        return HttpResponseForbidden("No autorizado")
    
    try:
        from migrate_prestashop import migrate_data
        from vincular_fotos import vincular_imagenes
        migrate_data()
        vincular_imagenes()
        from django.http import HttpResponse
        return HttpResponse("✅ Datos e imágenes vinculados correctamente. Ya podés volver al home.")
    except Exception as e:
        from django.http import HttpResponse
        return HttpResponse(f"❌ Error al importar: {str(e)}")


def _listar_impresoras_windows():
    """Devuelve lista de nombres de impresoras instaladas en Windows."""
    try:
        import subprocess
        res = subprocess.run(
            ['powershell', '-NoProfile', '-Command', 'Get-Printer | Select-Object -ExpandProperty Name'],
            capture_output=True, text=True, timeout=5
        )
        if res.returncode == 0:
            return [line.strip() for line in res.stdout.splitlines() if line.strip()]
    except Exception:
        pass
    return []


def _enviar_raw_windows(printer_name, raw_bytes):
    """Envía bytes RAW (TSPL) directamente al spooler de Windows sin diálogo."""
    import ctypes
    from ctypes import wintypes

    winspool = ctypes.WinDLL('winspool.drv', use_last_error=True)

    class DOC_INFO_1(ctypes.Structure):
        _fields_ = [
            ('pDocName', wintypes.LPWSTR),
            ('pOutputFile', wintypes.LPWSTR),
            ('pDatatype', wintypes.LPWSTR),
        ]

    hPrinter = wintypes.HANDLE()
    if not winspool.OpenPrinterW(printer_name, ctypes.byref(hPrinter), None):
        raise RuntimeError(f"No se pudo abrir la impresora '{printer_name}' (código {ctypes.get_last_error()}).")

    try:
        doc_info = DOC_INFO_1()
        doc_info.pDocName = 'Etiquetas 50x25mm'
        doc_info.pOutputFile = None
        doc_info.pDatatype = 'RAW'

        job_id = winspool.StartDocPrinterW(hPrinter, 1, ctypes.byref(doc_info))
        if job_id == 0:
            raise RuntimeError(f"StartDocPrinterW falló (código {ctypes.get_last_error()}).")
        try:
            if not winspool.StartPagePrinter(hPrinter):
                raise RuntimeError(f"StartPagePrinter falló (código {ctypes.get_last_error()}).")
            try:
                written = wintypes.DWORD(0)
                buf = ctypes.create_string_buffer(raw_bytes)
                if not winspool.WritePrinter(hPrinter, buf, len(raw_bytes), ctypes.byref(written)):
                    raise RuntimeError(f"WritePrinter falló (código {ctypes.get_last_error()}).")
            finally:
                winspool.EndPagePrinter(hPrinter)
        finally:
            winspool.EndDocPrinter(hPrinter)
    finally:
        winspool.ClosePrinter(hPrinter)


def _tspl_escape(text):
    return str(text or '').replace('"', "'").replace('\r', ' ').replace('\n', ' ')


def _to_ean13(code):
    s = str(code or '').strip().upper()
    digits = ''.join(ch for ch in s if ch.isdigit())
    if len(s) == 13 and s.isdigit():
        return s
    letters = ''.join(ch for ch in s if 'A' <= ch <= 'Z')[:3]
    prefix = ''.join(str(ord(ch))[-2:] for ch in letters)
    combined = ('779' + prefix + digits).ljust(12, '0')[:12]
    total = sum(int(combined[i]) * (1 if i % 2 == 0 else 3) for i in range(12))
    check = (10 - (total % 10)) % 10
    return combined + str(check)


def _generar_tspl_50x25(items, opts):
    """Genera comandos TSPL para Xprinter XP-365B en papel troquelado 50x25mm (203 DPI = 8 dots/mm)."""
    show_store = opts.get('show_store', True)
    show_price = opts.get('show_price', True)
    show_variant = opts.get('show_variant', True)
    show_barcode = opts.get('show_barcode', True)
    show_qr = opts.get('show_qr', True)
    qr_mode = opts.get('qr_mode', 'full')
    ox = int(round(float(opts.get('offset_x', 0) or 0) * 8))
    oy = int(round(float(opts.get('offset_y', 0) or 0) * 8))

    cmds = [
        'SIZE 58 mm, 34 mm',
        'GAP 2 mm, 0 mm',
        'REFERENCE 0,0',
        'DIRECTION 0,0',
        'SET TEAR ON',
        'DENSITY 8',
        'SPEED 4',
    ]

    for item in items:
        qty = max(1, int(item.get('qty', 1) or 1))
        codigo = str(item.get('codigo') or 'CM-001')
        nombre = _tspl_escape(item.get('nombre', ''))[:32]
        marca = _tspl_escape(item.get('marca', ''))
        precio = item.get('precio')
        color = _tspl_escape(item.get('color', ''))
        talle = _tspl_escape(item.get('talle', ''))
        estilo = _tspl_escape(item.get('estilo', ''))
        tipo = _tspl_escape(item.get('tipo', ''))

        top_left = 'CARLO MAGNO' if show_store else marca
        if show_store and marca and marca.lower() != 'carlo magno':
            top_left = f'CARLO MAGNO - {marca}'

        variant_parts = []
        if color:
            variant_parts.append(color)
        if talle:
            variant_parts.append(f'T.{talle}')
        if estilo:
            variant_parts.append(estilo)
        if tipo:
            variant_parts.append(tipo)
        variant_str = ' / '.join(variant_parts)[:36]

        cmds.append('CLS')
        if top_left:
            cmds.append(f'TEXT {12 + ox},{8 + oy},"1",0,1,1,"{_tspl_escape(top_left[:22])}"')
        if show_price and precio is not None and precio != '':
            try:
                precio_txt = f"${int(round(float(precio))):,}".replace(',', '.')
            except Exception:
                precio_txt = f"${precio}"
            cmds.append(f'TEXT {345 + ox},{10 + oy},"2",0,1,1,"{precio_txt}"')

        cmds.append(f'TEXT {14 + ox},{34 + oy},"2",0,1,1,"{nombre}"')
        if show_variant and variant_str:
            cmds.append(f'TEXT {14 + ox},{62 + oy},"1",0,1,1,"{variant_str}"')

        if show_barcode:
            ean13 = _to_ean13(codigo)
            cmds.append(f'BARCODE {14 + ox},{105 + oy},"EAN13",84,0,0,2,2,"{ean13}"')
            cmds.append(f'TEXT {14 + ox},{195 + oy},"1",0,1,1,"{_tspl_escape(codigo)}"')
        else:
            cmds.append(f'TEXT {14 + ox},{120 + oy},"2",0,1,1,"{_tspl_escape(codigo)}"')

        if show_qr:
            if qr_mode == 'url' and item.get('id'):
                qr_data = f"https://carlomagno.com.ar/productos/{item['id']}/"
            elif qr_mode == 'full':
                parts = [f"COD:{codigo}"]
                if nombre:
                    parts.append(f"PROD:{nombre}")
                if marca:
                    parts.append(f"MARCA:{marca}")
                if color:
                    parts.append(f"COLOR:{color}")
                if talle:
                    parts.append(f"TALLE:{talle}")
                if estilo:
                    parts.append(f"CORTE:{estilo}")
                if tipo:
                    parts.append(f"TIPO:{tipo}")
                qr_data = ' | '.join(parts)
            else:
                qr_data = codigo
            cmds.append(f'QRCODE {340 + ox},{102 + oy},M,4,A,0,"{_tspl_escape(qr_data)}"')

        cmds.append(f'PRINT {qty},1')

    return ('\r\n'.join(cmds) + '\r\n').encode('ascii', errors='replace')


@login_required(login_url='login')
def imprimir_etiquetas(request):
    """Módulo para diseñar e imprimir etiquetas 50x25mm (Xprinter XP-365B)."""
    productos = (
        Producto.objects
        .select_related('marca', 'categoria', 'estilo', 'tipo')
        .prefetch_related('marcas', 'stock_items__color', 'stock_items__talle')
        .order_by('nombre')
    )

    productos_data = []
    for p in productos:
        variantes = []
        for s in p.stock_items.all():
            variantes.append({
                'stock_id': s.id,
                'color': s.color.nombre,
                'color_hex': s.color.hex_code,
                'talle': s.talle.abbreviation or s.talle.nombre,
                'stock': s.stock,
            })
        marcas_list = [m.nombre for m in p.marcas.all()]
        if p.marca and p.marca.nombre not in marcas_list:
            marcas_list.insert(0, p.marca.nombre)
        productos_data.append({
            'id': p.id,
            'codigo': p.codigo or f"CM-{p.id:04d}",
            'nombre': p.nombre,
            'precio': float(p.precio),
            'marca': ', '.join(marcas_list),
            'estilo': p.estilo.nombre if p.estilo else '',
            'tipo': p.tipo.nombre if p.tipo else '',
            'esta_activo': p.esta_activo,
            'variantes': variantes,
        })

    return render(request, 'custom_admin/etiquetas.html', {
        'productos_json': json.dumps(productos_data, ensure_ascii=False),
        'total_productos': len(productos_data),
        'talles': Talle.objects.all().order_by('order', 'nombre'),
        'estilos': Estilo.objects.all().order_by('nombre'),
        'tipos': Tipo.objects.all().order_by('nombre'),
    })


@login_required(login_url='login')
@require_POST
def api_imprimir_etiquetas_directo(request):
    """Envía etiquetas TSPL 50x25mm directamente a la Xprinter XP-365B sin diálogo del navegador."""
    try:
        data = json.loads(request.body.decode('utf-8'))
        items = data.get('items') or []
        if not items:
            return JsonResponse({'success': False, 'error': 'La cola de impresión está vacía.'}, status=400)

        printer_name = (data.get('printer') or '').strip()
        if not printer_name:
            impresoras = _listar_impresoras_windows()
            printer_name = next(
                (imp for imp in impresoras if '365' in imp.lower() or 'xprinter' in imp.lower()),
                'Xprinter XP-365B'
            )

        opts = data.get('options') or {}
        raw_tspl = _generar_tspl_50x25(items, opts)
        _enviar_raw_windows(printer_name, raw_tspl)
        total = sum(max(1, int(i.get('qty', 1) or 1)) for i in items)
        return JsonResponse({'success': True, 'mensaje': f'Se enviaron {total} etiqueta(s) directo a {printer_name}.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url='login')
@require_POST
def api_actualizar_codigo_producto(request):
    """Actualiza el código de artículo de un producto existente desde el módulo de etiquetas."""
    try:
        data = json.loads(request.body.decode('utf-8'))
        producto_id = data.get('producto_id')
        nuevo_codigo = (data.get('codigo') or '').strip()
        if not producto_id or not nuevo_codigo:
            return JsonResponse({'success': False, 'error': 'Falta producto_id o código.'}, status=400)

        producto = get_object_or_404(Producto, pk=producto_id)
        if Producto.objects.filter(codigo=nuevo_codigo).exclude(pk=producto.pk).exists():
            return JsonResponse({'success': False, 'error': f'Ya existe otro producto con el código {nuevo_codigo}.'}, status=400)

        producto.codigo = nuevo_codigo
        producto.save(update_fields=['codigo'])
        return JsonResponse({
            'success': True,
            'codigo': producto.codigo,
            'mensaje': f'Código de "{producto.nombre}" actualizado a {producto.codigo}.'
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


def _solo_letras_sin_acentos(texto):
    norm = unicodedata.normalize('NFD', str(texto or ''))
    sin_acentos = ''.join(ch for ch in norm if unicodedata.category(ch) != 'Mn')
    return ''.join(ch for ch in sin_acentos if 'A' <= ch.upper() <= 'Z').upper()


def _alpha_pos_3(texto):
    letras = _solo_letras_sin_acentos(texto)
    if not letras:
        return None
    pos = max(1, min(26, (ord(letras[0]) - 65) + 1))
    return f"{pos:03d}"


@login_required(login_url='login')
@require_POST
def api_renovar_todos_codigos(request):
    """Regenera solo el código de los productos que tienen '(ver)' según el criterio actual."""
    try:
        productos = list(Producto.objects.select_related('marca', 'estilo', 'tipo').order_by('id'))
        usados = {
            p.codigo for p in productos
            if p.codigo and '(ver)' not in p.codigo.lower()
        }
        actualizados = 0

        with transaction.atomic():
            for p in productos:
                tiene_ver = '(ver)' in (p.codigo or '').lower() or '(ver)' in (p.nombre or '').lower()
                if not tiene_ver:
                    continue

                fuente = p.nombre or (p.marca.nombre if p.marca else 'CM')
                base = _solo_letras_sin_acentos(fuente)[:3].ljust(3, 'X')
                est_code = _alpha_pos_3(p.estilo.nombre if p.estilo else '')
                tip_code = _alpha_pos_3(p.tipo.nombre if p.tipo else '')

                if est_code and tip_code:
                    candidato = f"{base}-{est_code}-{tip_code}"
                elif est_code:
                    candidato = f"{base}-{est_code}"
                elif tip_code:
                    candidato = f"{base}-{tip_code}"
                else:
                    candidato = f"{base}-001"

                codigo_final = candidato
                sufijo = 2
                while codigo_final in usados:
                    codigo_final = f"{candidato}-{sufijo}"
                    sufijo += 1
                usados.add(codigo_final)

                if p.codigo != codigo_final:
                    p.codigo = codigo_final
                    p.save(update_fields=['codigo'])
                    actualizados += 1

        return JsonResponse({
            'success': True,
            'actualizados': actualizados,
            'total': len(productos),
            'mensaje': f'Se renovaron {actualizados} producto(s) con "(ver)".'
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@login_required(login_url='login')
@require_POST
def api_sumar_stock_bloque(request):
    """Suma stock en bloque para múltiples talles de un mismo producto y color."""
    if not request.user.is_staff:
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)
    try:
        data = json.loads(request.body.decode('utf-8'))
        codigo = (data.get('codigo') or '').strip()
        color_id = data.get('color_id')
        items = data.get('items') or []

        if not codigo or not color_id or not items:
            return JsonResponse({'success': False, 'error': 'Faltan datos (código, color o talles).'}, status=400)

        database = router.db_for_write(ProductoStock)
        producto = Producto.objects.using(database).filter(codigo=codigo).first()
        if producto is None:
            return JsonResponse({'success': False, 'error': f'No se encontró el artículo {codigo}.'}, status=404)

        color = get_object_or_404(Color.objects.using(database), pk=color_id)
        sumados = []

        with transaction.atomic(using=database):
            for it in items:
                talle_id = it.get('talle_id')
                qty = int(it.get('cantidad') or 0)
                if not talle_id or qty <= 0:
                    continue
                talle = Talle.objects.using(database).filter(pk=talle_id).first()
                if not talle:
                    continue
                ps, _ = ProductoStock.objects.using(database).get_or_create(
                    producto_id=producto.pk,
                    color_id=color.pk,
                    talle_id=talle.pk,
                    defaults={'stock': 0},
                )
                ps.stock += qty
                ps.save(using=database)
                sumados.append(f"+{qty} {talle.abbreviation or talle.nombre}")

        if not sumados:
            return JsonResponse({'success': False, 'error': 'No se pudo sumar ningún talle válido.'}, status=400)

        stocks = list(
            ProductoStock.objects.using(database)
            .filter(producto_id=producto.pk)
            .values('id', 'color_id', 'talle_id', 'stock')
        )
        return JsonResponse({
            'success': True,
            'mensaje': f'Bloque sumado ({color.nombre}): ' + ', '.join(sumados),
            'stocks': stocks,
        })
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ==================== MÓDULOS ERP / POS (0 mi sistema) ====================

@login_required(login_url='login')
def ventas_panel(request):
    if not request.user.is_staff:
        return redirect('inicio')

    ventas = (
        Venta.objects.select_related('cliente', 'vendedor')
        .prefetch_related('items', 'pagos')
        .order_by('-fecha')[:200]
    )
    return render(request, 'custom_admin/ventas.html', {
        'ventas': ventas,
    })


@login_required(login_url='login')
def pedidos_panel(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        pedido_id = request.POST.get('pedido_id')
        estado = request.POST.get('estado_pago')
        pedido = Pedido.objects.filter(id=pedido_id).first()
        if pedido and estado in {'pendiente', 'pagado', 'fallido'}:
            pedido.estado_pago = estado
            pedido.save(update_fields=['estado_pago'])
            messages.success(request, f'Pedido #{pedido.id} actualizado.')
        return redirect('pedidos_panel')

    pedidos = (
        Pedido.objects.select_related('usuario', 'cupon')
        .prefetch_related('items')
        .order_by('-fecha_creacion')[:200]
    )
    return render(request, 'custom_admin/pedidos.html', {
        'pedidos': pedidos,
    })


@login_required(login_url='login')
def cupones_panel(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'crear_cupon':
            codigo = request.POST.get('codigo', '').strip().upper()
            descuento = request.POST.get('descuento_porcentaje') or 0
            if codigo:
                cupon, creado = Cupon.objects.get_or_create(
                    codigo=codigo,
                    defaults={
                        'descuento_porcentaje': descuento,
                        'activo': True,
                    },
                )
                if creado:
                    messages.success(request, f'Cupón "{codigo}" creado.')
                else:
                    messages.warning(request, f'Ya existe el cupón "{codigo}".')
        elif accion == 'toggle_cupon':
            cupon = Cupon.objects.filter(id=request.POST.get('cupon_id')).first()
            if cupon:
                cupon.activo = not cupon.activo
                cupon.save(update_fields=['activo'])
                messages.success(request, f'Cupón "{cupon.codigo}" actualizado.')
        return redirect('cupones_panel')

    return render(request, 'custom_admin/cupones.html', {
        'cupones': Cupon.objects.order_by('-id').all(),
    })

@login_required(login_url='login')
def proveedores_panel(request):
    if not request.user.is_staff:
        return redirect('home')
    from productos.models import Proveedor, PedidoProveedor, VencimientoProveedor
    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'crear_proveedor':
            nombre = request.POST.get('nombre', '').strip()
            if nombre:
                Proveedor.objects.create(
                    nombre=nombre,
                    cuit=request.POST.get('cuit', '').strip(),
                    telefono=request.POST.get('telefono', '').strip(),
                    email=request.POST.get('email', '').strip(),
                )
                messages.success(request, f'Proveedor "{nombre}" creado.')
        elif accion == 'pagar_vencimiento':
            vid = request.POST.get('vencimiento_id')
            VencimientoProveedor.objects.filter(id=vid).update(pagado=True)
            messages.success(request, 'Vencimiento marcado como pagado.')
        return redirect('proveedores_panel')
    return render(request, 'custom_admin/proveedores.html', {
        'proveedores': Proveedor.objects.all(),
        'pedidos': PedidoProveedor.objects.select_related('proveedor').all()[:50],
        'vencimientos': VencimientoProveedor.objects.select_related('proveedor').all()[:50],
    })


@login_required(login_url='login')
def vendedores_tarjetas_panel(request):
    if not request.user.is_staff:
        return redirect('home')
    from productos.models import Vendedor, Tarjeta
    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'crear_vendedor':
            nombre = request.POST.get('nombre', '').strip()
            if nombre:
                Vendedor.objects.create(
                    nombre=nombre,
                    telefono=request.POST.get('telefono', '').strip(),
                    comision=request.POST.get('comision') or 0,
                )
                messages.success(request, f'Vendedor "{nombre}" agregado.')
        elif accion == 'crear_tarjeta':
            nombre = request.POST.get('nombre', '').strip()
            if nombre:
                Tarjeta.objects.create(
                    nombre=nombre,
                    cuotas=int(request.POST.get('cuotas') or 1),
                    recargo=request.POST.get('recargo') or 0,
                )
                messages.success(request, f'Plan de tarjeta "{nombre}" agregado.')
        return redirect('vendedores_tarjetas_panel')
    return render(request, 'custom_admin/vendedores_tarjetas.html', {
        'vendedores': Vendedor.objects.all(),
        'tarjetas': Tarjeta.objects.all(),
    })


@login_required(login_url='login')
def caja_promos_panel(request):
    if not request.user.is_staff:
        return redirect('home')
    from productos.models import MovimientoCaja, RubroCaja, Promocion
    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'crear_promo':
            nombre = request.POST.get('nombre', '').strip()
            if nombre:
                Promocion.objects.create(
                    nombre=nombre,
                    descuento_pct=request.POST.get('descuento_pct') or 0,
                    activa=True,
                )
                messages.success(request, f'Promoción "{nombre}" creada.')
        elif accion == 'toggle_promo':
            pid = request.POST.get('promo_id')
            promo = Promocion.objects.filter(id=pid).first()
            if promo:
                promo.activa = not promo.activa
                promo.save()
        elif accion == 'crear_rubro':
            nombre = request.POST.get('nombre', '').strip()
            if nombre:
                RubroCaja.objects.create(nombre=nombre, tipo=request.POST.get('tipo', 'EGRESO'))
                messages.success(request, f'Rubro "{nombre}" creado.')
        return redirect('caja_promos_panel')
    return render(request, 'custom_admin/caja_promos.html', {
        'movimientos': MovimientoCaja.objects.select_related('rubro').all()[:60],
        'rubros': RubroCaja.objects.all(),
        'promociones': Promocion.objects.all(),
    })


@login_required(login_url='login')
def articulos_precios(request):
    if not request.user.is_staff:
        return redirect('inicio')

    productos = Producto.objects.select_related('categoria', 'marca').order_by('nombre')
    busqueda = request.GET.get('q', '').strip()
    categoria_id = request.GET.get('categoria', '').strip()
    marca_id = request.GET.get('marca', '').strip()
    if busqueda:
        productos = productos.filter(
            Q(nombre__icontains=busqueda) | Q(codigo__icontains=busqueda)
        )
    if categoria_id.isdigit():
        productos = productos.filter(categoria_id=int(categoria_id))
    if marca_id.isdigit():
        productos = productos.filter(
            Q(marca_id=int(marca_id)) | Q(marcas__id=int(marca_id))
        ).distinct()

    pagina = Paginator(productos, 50).get_page(request.GET.get('page'))
    return render(request, 'custom_admin/articulos_precios.html', {
        'pagina': pagina,
        'busqueda': busqueda,
        'categoria_id': categoria_id,
        'marca_id': marca_id,
        'categorias': Categoria.objects.order_by('nombre'),
        'marcas': Marca.objects.order_by('nombre'),
    })


@login_required(login_url='login')
def articulos_ajustar_precios(request, filtro):
    if not request.user.is_staff:
        return redirect('inicio')
    if filtro not in {'rubro', 'marca'}:
        return redirect('admin_productos')

    opciones = Categoria.objects.order_by('nombre') if filtro == 'rubro' else Marca.objects.order_by('nombre')
    etiqueta = 'rubro' if filtro == 'rubro' else 'marca'
    opcion_id = request.POST.get('opcion_id', '') if request.method == 'POST' else request.GET.get('opcion_id', '')
    porcentaje_texto = request.POST.get('porcentaje', '') if request.method == 'POST' else ''
    productos = Producto.objects.none()
    opcion = None

    if opcion_id.isdigit():
        opcion = opciones.filter(pk=int(opcion_id)).first()
        if opcion:
            if filtro == 'rubro':
                productos = Producto.objects.filter(categoria=opcion)
            else:
                productos = Producto.objects.filter(
                    Q(marca=opcion) | Q(marcas=opcion)
                ).distinct()

    if request.method == 'POST':
        if not opcion:
            messages.error(request, f'Seleccioná un {etiqueta} válido.')
        elif request.POST.get('confirmar') != '1':
            messages.error(request, 'Confirmá el cambio antes de aplicarlo.')
        else:
            try:
                porcentaje = Decimal(porcentaje_texto.replace(',', '.'))
            except (InvalidOperation, AttributeError):
                messages.error(request, 'Ingresá un porcentaje válido.')
            else:
                if porcentaje <= Decimal('-100') or porcentaje > Decimal('500'):
                    messages.error(request, 'El porcentaje debe ser mayor a -100 y no superar 500.')
                elif porcentaje == 0:
                    messages.error(request, 'El porcentaje no puede ser cero.')
                else:
                    factor = Decimal('1') + porcentaje / Decimal('100')
                    with transaction.atomic():
                        productos_bloqueados = list(
                            productos.select_for_update().order_by('pk')
                        )
                        for producto in productos_bloqueados:
                            producto.precio = (
                                producto.precio * factor
                            ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                        Producto.objects.bulk_update(productos_bloqueados, ['precio'])
                    messages.success(
                        request,
                        f'Se ajustó el precio de {len(productos_bloqueados)} artículo(s) '
                        f'en {porcentaje:+}% para {opcion}.',
                    )

    return render(request, 'custom_admin/articulos_ajustar_precios.html', {
        'filtro': filtro,
        'etiqueta': etiqueta,
        'opciones': opciones,
        'opcion_id': opcion_id,
        'porcentaje': porcentaje_texto,
        'productos': productos.select_related('categoria', 'marca').order_by('nombre')[:100],
        'opcion': opcion,
    })


@login_required(login_url='login')
def articulos_ventas_resumen(request):
    if not request.user.is_staff:
        return redirect('inicio')

    desde_texto = request.GET.get('desde', '').strip()
    hasta_texto = request.GET.get('hasta', '').strip()
    desde = parse_date(desde_texto) if desde_texto else None
    hasta = parse_date(hasta_texto) if hasta_texto else None
    errores = []
    if desde_texto and not desde:
        errores.append('La fecha inicial no es válida.')
    if hasta_texto and not hasta:
        errores.append('La fecha final no es válida.')
    if desde and hasta and desde > hasta:
        errores.append('La fecha inicial no puede ser posterior a la final.')
    for error in errores:
        messages.error(request, error)

    items = VentaItem.objects.filter(
        venta__estado='COBRADA',
    ).exclude(venta__tipo_comprobante__in=['PRESUPUESTO', 'NC', 'ND'])
    if desde and not errores:
        items = items.filter(venta__fecha__date__gte=desde)
    if hasta and not errores:
        items = items.filter(venta__fecha__date__lte=hasta)
    resumen = list(
        items.values(
            'producto_id',
            'producto__codigo',
            'producto__nombre',
        ).annotate(
            unidades=Sum('cantidad'),
            total=Sum('subtotal'),
        ).order_by('-total')
    )
    return render(request, 'custom_admin/articulos_ventas_resumen.html', {
        'resumen': resumen,
        'desde': desde_texto,
        'hasta': hasta_texto,
        'total_vendido': sum((fila['total'] or Decimal('0')) for fila in resumen),
    })


@login_required(login_url='login')
def articulos_stock_critico(request):
    if not request.user.is_staff:
        return redirect('inicio')

    umbral_texto = request.GET.get('umbral', '2')
    try:
        umbral = int(umbral_texto)
    except (TypeError, ValueError):
        umbral = 2
        messages.error(request, 'El umbral debe ser un número entero.')
    if umbral < 0 or umbral > 10000:
        umbral = 2
        messages.error(request, 'El umbral debe estar entre 0 y 10000.')

    productos = (
        Producto.objects.select_related('categoria', 'marca')
        .annotate(
            stock_actual=Coalesce(
                Sum('stock_items__stock'),
                Value(0),
                output_field=IntegerField(),
            )
        )
        .filter(stock_actual__lte=umbral)
        .order_by('stock_actual', 'nombre')
    )
    return render(request, 'custom_admin/articulos_stock_critico.html', {
        'productos': productos,
        'umbral': umbral,
    })


@login_required(login_url='login')
def articulos_exportar(request):
    if not request.user.is_staff:
        return redirect('inicio')

    productos = (
        Producto.objects.select_related('categoria', 'marca')
        .annotate(
            stock_actual=Coalesce(
                Sum('stock_items__stock'),
                Value(0),
                output_field=IntegerField(),
            )
        )
        .order_by('codigo', 'nombre')
    )
    return workbook_response(
        'articulos.xlsx',
        [
            'codigo', 'nombre', 'descripcion', 'categoria', 'marca',
            'precio', 'costo_actual', 'stock_actual', 'esta_activo',
        ],
        (
            [
                producto.codigo or '',
                producto.nombre,
                producto.descripcion,
                producto.categoria.nombre if producto.categoria else '',
                producto.marca.nombre if producto.marca else '',
                producto.precio,
                producto.costo_actual,
                producto.stock_actual,
                producto.esta_activo,
            ]
            for producto in productos
        ),
        sheet_name='Articulos',
    )


@login_required(login_url='login')
def articulos_importar(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        archivo = request.FILES.get('archivo')
        if not archivo:
            messages.error(request, 'Seleccioná un archivo XLSX.')
        elif archivo.size > 5 * 1024 * 1024:
            messages.error(request, 'El archivo no puede superar los 5 MB.')
        elif not archivo.name.lower().endswith('.xlsx'):
            messages.error(request, 'El formato aceptado es .xlsx.')
        else:
            try:
                libro = load_workbook(archivo, read_only=True, data_only=True)
            except (InvalidFileException, zipfile.BadZipFile):
                messages.error(request, 'El archivo Excel está dañado o no es válido.')
            else:
                filas = libro.active.iter_rows(values_only=True)
                encabezados = [
                    str(value or '').strip().lower()
                    for value in (next(filas, None) or [])
                ]
                requeridos = {'codigo', 'nombre', 'descripcion', 'precio'}
                if not requeridos.issubset(encabezados):
                    messages.error(
                        request,
                        'El Excel debe incluir codigo, nombre, descripcion y precio.',
                    )
                else:
                    preparados = []
                    errores = []
                    codigos_vistos = set()
                    for numero_fila, valores in enumerate(filas, start=2):
                        if not any(value is not None and str(value).strip() for value in valores):
                            continue
                        fila = dict(zip(encabezados, valores))
                        codigo = str(fila.get('codigo') or '').strip()
                        if not codigo:
                            errores.append(f'Fila {numero_fila}: falta el código.')
                            continue
                        if codigo in codigos_vistos:
                            errores.append(f'Fila {numero_fila}: código duplicado ({codigo}).')
                            continue
                        codigos_vistos.add(codigo)

                        producto = Producto.objects.filter(codigo=codigo).first()
                        datos = {
                            'codigo': codigo,
                            'nombre': str(fila.get('nombre') or '').strip(),
                            'descripcion': str(fila.get('descripcion') or '').strip(),
                        }
                        try:
                            datos['precio'] = Decimal(str(fila.get('precio')).replace(',', '.'))
                            if fila.get('costo_actual') not in (None, ''):
                                datos['costo_actual'] = Decimal(
                                    str(fila['costo_actual']).replace(',', '.')
                                )
                        except (InvalidOperation, ValueError):
                            errores.append(f'Fila {numero_fila}: precio o costo inválido.')
                            continue

                        if 'categoria' in encabezados:
                            categoria_nombre = str(fila.get('categoria') or '').strip()
                            categoria = Categoria.objects.filter(
                                nombre__iexact=categoria_nombre,
                            ).first() if categoria_nombre else None
                            if categoria_nombre and not categoria:
                                errores.append(
                                    f'Fila {numero_fila}: no existe la categoría "{categoria_nombre}".'
                                )
                                continue
                            datos['categoria'] = categoria
                        if 'marca' in encabezados:
                            marca_nombre = str(fila.get('marca') or '').strip()
                            marca = Marca.objects.filter(
                                nombre__iexact=marca_nombre,
                            ).first() if marca_nombre else None
                            if marca_nombre and not marca:
                                errores.append(
                                    f'Fila {numero_fila}: no existe la marca "{marca_nombre}".'
                                )
                                continue
                            datos['marca'] = marca
                        if 'esta_activo' in encabezados:
                            activo = str(fila.get('esta_activo') or '').strip().lower()
                            if activo not in {'1', '0', 'true', 'false', 'si', 'sí', 'no'}:
                                errores.append(
                                    f'Fila {numero_fila}: esta_activo debe ser verdadero o falso.'
                                )
                                continue
                            datos['esta_activo'] = activo in {'1', 'true', 'si', 'sí'}

                        producto = producto or Producto()
                        for campo, valor in datos.items():
                            setattr(producto, campo, valor)
                        try:
                            producto.full_clean(exclude=['imagen'])
                        except ValidationError as exc:
                            errores.append(
                                f'Fila {numero_fila}: {exc.messages}'
                            )
                            continue
                        preparados.append(producto)

                    libro.close()
                    if not preparados and not errores:
                        messages.error(request, 'El Excel no contiene artículos para importar.')
                    elif errores:
                        messages.error(
                            request,
                            'No se importó ningún artículo. Revisá: '
                            + ' | '.join(errores[:5]),
                        )
                    else:
                        with transaction.atomic():
                            for producto in preparados:
                                producto.save()
                        messages.success(
                            request,
                            f'Se importaron o actualizaron {len(preparados)} artículos.',
                        )

    return render(request, 'custom_admin/articulos_importar.html')


@login_required(login_url='login')
def ventas_caja(request, solo_ingresos=False):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST' and not solo_ingresos:
        concepto = request.POST.get('concepto', '').strip()
        tipo = request.POST.get('tipo', '').upper()
        medio = request.POST.get('medio_pago', '').upper()
        rubro_external_id = request.POST.get('rubro_id', '')
        try:
            monto = Decimal(request.POST.get('monto', '').replace(',', '.'))
        except (InvalidOperation, AttributeError):
            monto = Decimal('0')
        medios_validos = {
            value for value, _ in Venta.MEDIO_PAGO
            if value not in {'MIXTO', 'CTA_CTE'}
        }
        try:
            rubro = RubroCaja.objects.get(
                external_id=uuid.UUID(rubro_external_id),
                tipo=tipo,
            )
        except (RubroCaja.DoesNotExist, ValueError, TypeError, AttributeError):
            rubro = None
        if tipo not in {'INGRESO', 'EGRESO'} or medio not in medios_validos:
            messages.error(request, 'El tipo o medio de pago seleccionado no es válido.')
        elif not rubro:
            messages.error(request, 'Seleccioná un rubro válido para el movimiento.')
        elif not concepto or monto <= 0 or monto.as_tuple().exponent < -2:
            messages.error(request, 'Ingresá un concepto y un importe positivo de hasta dos decimales.')
        else:
            MovimientoCaja.objects.create(
                tipo=tipo,
                rubro=rubro,
                concepto=concepto[:160],
                monto=monto,
                medio_pago=medio,
            )
            messages.success(request, 'Movimiento registrado en caja.')
            return redirect('ventas_control_caja')

    desde_texto = request.GET.get('desde', '').strip()
    hasta_texto = request.GET.get('hasta', '').strip()
    desde = parse_date(desde_texto) if desde_texto else None
    hasta = parse_date(hasta_texto) if hasta_texto else None
    if desde_texto and not desde:
        messages.error(request, 'La fecha inicial no es válida.')
    if hasta_texto and not hasta:
        messages.error(request, 'La fecha final no es válida.')
    movimientos = MovimientoCaja.objects.select_related('rubro', 'venta')
    if solo_ingresos:
        movimientos = movimientos.filter(tipo='INGRESO')
    if desde:
        movimientos = movimientos.filter(fecha__date__gte=desde)
    if hasta:
        movimientos = movimientos.filter(fecha__date__lte=hasta)

    ingresos = movimientos.filter(tipo='INGRESO').aggregate(total=Sum('monto'))['total'] or Decimal('0')
    egresos = movimientos.filter(tipo='EGRESO').aggregate(total=Sum('monto'))['total'] or Decimal('0')
    movimientos = movimientos.order_by('-fecha')[:300]
    return render(request, 'custom_admin/ventas_caja.html', {
        'movimientos': movimientos,
        'ingresos': ingresos,
        'egresos': egresos,
        'saldo': ingresos - egresos,
        'desde': desde_texto,
        'hasta': hasta_texto,
        'solo_ingresos': solo_ingresos,
        'medios_pago': [
            (value, label)
            for value, label in Venta.MEDIO_PAGO
            if value not in {'MIXTO', 'CTA_CTE'}
        ],
        'rubros': RubroCaja.objects.order_by('tipo', 'nombre'),
    })


@login_required(login_url='login')
def ventas_presupuestos(request):
    if not request.user.is_staff:
        return redirect('inicio')
    ventas = Venta.objects.filter(tipo_comprobante='PRESUPUESTO').select_related(
        'cliente', 'vendedor',
    ).order_by('-fecha')[:300]
    return render(request, 'custom_admin/ventas_documentos.html', {
        'titulo': 'Resumen de Presupuestos',
        'ventas': ventas,
        'icono': 'fa-file-alt',
    })


@login_required(login_url='login')
def ventas_prefacturas(request):
    if not request.user.is_staff:
        return redirect('inicio')
    ventas = Venta.objects.filter(
        Q(estado='SUSPENDIDA') | Q(estado_fiscal='PENDIENTE_ARCA'),
    ).select_related('cliente', 'comprobante_referencia').order_by('-fecha')[:300]
    return render(request, 'custom_admin/ventas_documentos.html', {
        'titulo': 'Panel de Prefacturas',
        'ventas': ventas,
        'icono': 'fa-file-invoice',
    })


@login_required(login_url='login')
def ventas_preventa(request):
    if not request.user.is_staff:
        return redirect('inicio')
    ventas = Venta.objects.filter(estado='SUSPENDIDA').select_related(
        'cliente', 'vendedor',
    ).order_by('-fecha')[:300]
    return render(request, 'custom_admin/ventas_documentos.html', {
        'titulo': 'Gestión Preventa',
        'ventas': ventas,
        'icono': 'fa-clipboard-list',
    })


@login_required(login_url='login')
def ventas_emitir_nota(request, tipo):
    if not request.user.is_staff:
        return redirect('inicio')
    tipo = tipo.upper()
    if tipo not in {'NC', 'ND'}:
        return redirect('ventas_panel')

    comprobantes_base = Venta.objects.filter(
        tipo_comprobante__in=['TICKET', 'FACTURA_INT'],
        estado='COBRADA',
    ).select_related('cliente').order_by('-fecha')
    if request.method == 'POST':
        comprobante = get_object_or_404(
            comprobantes_base,
            pk=request.POST.get('comprobante_id'),
        )
        motivo = request.POST.get('motivo', '').strip()
        try:
            importe = Decimal(request.POST.get('importe', '').replace(',', '.'))
        except (InvalidOperation, AttributeError):
            importe = Decimal('0')
        if not motivo or importe <= 0 or importe.as_tuple().exponent < -2:
            messages.error(request, 'Ingresá un motivo y un importe positivo válido.')
        else:
            creditos_previos = Venta.objects.filter(
                comprobante_referencia=comprobante,
                tipo_comprobante='NC',
            ).exclude(estado='ANULADA').aggregate(total=Sum('total'))['total'] or Decimal('0')
            if tipo == 'NC' and importe + creditos_previos > comprobante.total:
                messages.error(
                    request,
                    'El total de las notas de crédito no puede superar el comprobante original.',
                )
            else:
                with transaction.atomic():
                    nota = Venta.objects.create(
                        tipo_comprobante=tipo,
                        comprobante_referencia=comprobante,
                        detalle_comprobante=motivo[:200],
                        cliente=comprobante.cliente,
                        vendedor=request.user,
                        medio_pago=comprobante.medio_pago,
                        subtotal=importe,
                        total=importe,
                        estado='SUSPENDIDA',
                        estado_fiscal='PENDIENTE_ARCA',
                    )
                    nota.numero = f'{tipo}-{nota.pk:06d}'
                    nota.save(update_fields=['numero'])
                messages.warning(
                    request,
                    f'{nota.get_tipo_comprobante_display()} {nota.numero} quedó como borrador. '
                    'No tiene validez fiscal hasta obtener CAE de ARCA.',
                )
                return redirect('ventas_panel')

    return render(request, 'custom_admin/venta_nota_form.html', {
        'tipo': tipo,
        'titulo': 'Emitir Nota de Crédito' if tipo == 'NC' else 'Emitir Nota de Débito',
        'comprobantes': comprobantes_base[:300],
    })


@login_required(login_url='login')
def ventas_exportar(request):
    if not request.user.is_staff:
        return redirect('inicio')
    ventas = Venta.objects.select_related(
        'cliente', 'comprobante_referencia',
    ).order_by('fecha')
    return workbook_response(
        'comprobantes.xlsx',
        [
            'numero', 'tipo_comprobante', 'fecha', 'estado', 'total',
            'medio_pago', 'cliente_email', 'referencia_numero', 'detalle',
        ],
        (
            [
                venta.numero,
                venta.tipo_comprobante,
                timezone.localtime(venta.fecha).replace(tzinfo=None),
                venta.estado,
                venta.total,
                venta.medio_pago,
                venta.cliente.email if venta.cliente else '',
                venta.comprobante_referencia.numero if venta.comprobante_referencia else '',
                venta.detalle_comprobante,
            ]
            for venta in ventas
        ),
        sheet_name='Comprobantes',
    )


@login_required(login_url='login')
def ventas_importar(request):
    if not request.user.is_staff:
        return redirect('inicio')
    if request.method == 'POST':
        archivo = request.FILES.get('archivo')
        if not archivo:
            messages.error(request, 'Seleccioná un archivo XLSX.')
        elif archivo.size > 5 * 1024 * 1024:
            messages.error(request, 'El archivo no puede superar los 5 MB.')
        elif not archivo.name.lower().endswith('.xlsx'):
            messages.error(request, 'El formato aceptado es .xlsx.')
        else:
            try:
                libro = load_workbook(archivo, read_only=True, data_only=True)
            except (InvalidFileException, zipfile.BadZipFile):
                messages.error(request, 'El archivo Excel está dañado o no es válido.')
            else:
                filas = libro.active.iter_rows(values_only=True)
                encabezados = [
                    str(value or '').strip().lower()
                    for value in (next(filas, None) or [])
                ]
                requeridos = {
                    'numero', 'tipo_comprobante', 'fecha', 'estado', 'total',
                    'medio_pago',
                }
                if not requeridos.issubset(encabezados):
                    messages.error(
                        request,
                        'El Excel debe incluir numero, tipo_comprobante, fecha, estado, total y medio_pago.',
                    )
                else:
                    preparados = []
                    errores = []
                    numeros_vistos = set()
                    tipos_validos = {value for value, _ in Venta.TIPO_COMPROBANTE}
                    estados_validos = {'COBRADA', 'SUSPENDIDA', 'PRESUPUESTO', 'ANULADA'}
                    medios_validos = {value for value, _ in Venta.MEDIO_PAGO}
                    for numero_fila, valores in enumerate(filas, start=2):
                        if not any(value is not None and str(value).strip() for value in valores):
                            continue
                        fila = dict(zip(encabezados, valores))
                        numero = str(fila.get('numero') or '').strip()
                        tipo = str(fila.get('tipo_comprobante') or '').strip().upper()
                        estado = str(fila.get('estado') or '').strip().upper()
                        medio = str(fila.get('medio_pago') or '').strip().upper()
                        if not numero or numero in numeros_vistos or Venta.objects.filter(numero=numero).exists():
                            errores.append(f'Fila {numero_fila}: número vacío o ya existente ({numero}).')
                            continue
                        numeros_vistos.add(numero)
                        if tipo not in tipos_validos or estado not in estados_validos or medio not in medios_validos:
                            errores.append(f'Fila {numero_fila}: tipo, estado o medio de pago inválido.')
                            continue
                        try:
                            total = Decimal(str(fila.get('total')).replace(',', '.'))
                        except (InvalidOperation, ValueError):
                            errores.append(f'Fila {numero_fila}: total inválido.')
                            continue
                        fecha_valor = fila.get('fecha')
                        if isinstance(fecha_valor, datetime):
                            fecha = timezone.make_aware(fecha_valor) if timezone.is_naive(fecha_valor) else fecha_valor
                        elif isinstance(fecha_valor, str):
                            fecha = parse_datetime(fecha_valor)
                            if fecha and timezone.is_naive(fecha):
                                fecha = timezone.make_aware(fecha)
                        else:
                            fecha = None
                        if total < 0 or not fecha:
                            errores.append(f'Fila {numero_fila}: fecha inválida o total negativo.')
                            continue
                        email = str(fila.get('cliente_email') or '').strip()
                        cliente = Cliente.objects.filter(email__iexact=email).first() if email else None
                        if email and not cliente:
                            errores.append(f'Fila {numero_fila}: no existe el cliente {email}.')
                            continue
                        preparados.append(Venta(
                            numero=numero,
                            tipo_comprobante=tipo,
                            fecha=fecha,
                            estado=estado,
                            estado_fiscal='INTERNA',
                            subtotal=total,
                            total=total,
                            medio_pago=medio,
                            cliente=cliente,
                            detalle_comprobante=str(fila.get('detalle') or '')[:200],
                        ))
                    libro.close()
                    if not preparados and not errores:
                        messages.error(request, 'El Excel no contiene comprobantes para importar.')
                    elif errores:
                        messages.error(
                            request,
                            'No se importó ningún comprobante. Revisá: '
                            + ' | '.join(errores[:5]),
                        )
                    else:
                        with transaction.atomic():
                            for venta in preparados:
                                venta.save()
                        messages.success(
                            request,
                            f'Se importaron {len(preparados)} comprobantes históricos. '
                            'No se modificaron stock ni caja.',
                        )
    return render(request, 'custom_admin/ventas_importar.html')


@login_required(login_url='login')
def ventas_reparto(request):
    if not request.user.is_staff:
        return redirect('inicio')
    if request.method == 'POST':
        pedido_id = request.POST.get('pedido_id')
        estado = request.POST.get('estado_entrega')
        if estado not in {value for value, _ in Pedido.ESTADOS_ENTREGA}:
            messages.error(request, 'Estado de entrega inválido.')
        else:
            pedido = get_object_or_404(Pedido, pk=pedido_id)
            pedido.estado_entrega = estado
            pedido.save(update_fields=['estado_entrega'])
            messages.success(request, f'Pedido #{pedido.pk}: estado de entrega actualizado.')
        return redirect('ventas_reparto')

    pedidos = Pedido.objects.filter(
        estado_pago='pagado',
    ).order_by('direccion', 'fecha_creacion')
    return render(request, 'custom_admin/ventas_reparto.html', {
        'pedidos': pedidos[:500],
        'estados_entrega': Pedido.ESTADOS_ENTREGA,
    })


@login_required(login_url='login')
def ventas_reparto_exportar(request):
    if not request.user.is_staff:
        return redirect('inicio')
    pedidos = Pedido.objects.filter(estado_pago='pagado').order_by(
        'direccion', 'fecha_creacion',
    )
    return workbook_response(
        'reparto_pedidos.xlsx',
        ['pedido', 'fecha', 'cliente', 'email', 'direccion', 'total', 'estado_entrega'],
        (
            [
                pedido.pk,
                timezone.localtime(pedido.fecha_creacion).replace(tzinfo=None),
                pedido.nombre_completo,
                pedido.email,
                pedido.direccion,
                pedido.total,
                pedido.get_estado_entrega_display(),
            ]
            for pedido in pedidos
        ),
        sheet_name='Reparto',
    )


@login_required(login_url='login')
def compras_documentos(request, tipo='COMPROBANTE'):
    if not request.user.is_staff:
        return redirect('inicio')
    tipos_validos = {
        'COMPROBANTE': ('Comprobantes de Compra', 'COMPROBANTE'),
        'COMPRA_ARTICULOS': ('Compras de Artículos', 'COMPRA_ARTICULOS'),
        'GASTO': ('Comprobantes de Gastos', 'GASTO'),
    }
    if tipo not in tipos_validos:
        return redirect('compras_documentos')
    titulo, tipo_documento = tipos_validos[tipo]

    if request.method == 'POST':
        proveedor_id = request.POST.get('proveedor_id')
        proveedor = get_object_or_404(Proveedor, pk=proveedor_id)
        numero = request.POST.get('numero', '').strip()
        fecha = parse_date(request.POST.get('fecha', '').strip())
        vencimiento = parse_date(request.POST.get('vencimiento', '').strip()) if request.POST.get('vencimiento', '').strip() else None
        detalle = request.POST.get('detalle', '').strip()
        try:
            total = Decimal(request.POST.get('total', '').replace(',', '.'))
        except (InvalidOperation, AttributeError):
            total = Decimal('-1')
        if not fecha or total < 0:
            messages.error(request, 'Ingresá una fecha válida y un total positivo o cero.')
        elif numero and DocumentoProveedor.objects.filter(proveedor=proveedor, numero=numero).exists():
            messages.error(request, 'Ya existe un documento con ese número para el proveedor.')
        else:
            with transaction.atomic():
                documento = DocumentoProveedor.objects.create(
                    proveedor=proveedor,
                    tipo=tipo_documento,
                    numero=numero,
                    fecha=fecha,
                    vencimiento=vencimiento,
                    detalle=detalle[:200],
                    total=total,
                    registrado_por=request.user,
                )
                if total > 0:
                    MovimientoProveedor.objects.create(
                        proveedor=proveedor,
                        documento=documento,
                        tipo='CARGO',
                        concepto=f'{titulo} {numero or documento.pk}',
                        monto=total,
                    )
                if vencimiento:
                    VencimientoProveedor.objects.create(
                        proveedor=proveedor,
                        documento=documento,
                        fecha_venc=vencimiento,
                        concepto=f'{titulo} {numero or documento.pk}',
                        monto=total,
                    )
            messages.success(request, f'Se registró {titulo[:-1].lower()} #{documento.pk}.')
            return redirect('compras_documentos', tipo=tipo)

    documentos = DocumentoProveedor.objects.select_related(
        'proveedor', 'registrado_por',
    ).filter(tipo=tipo_documento).order_by('-fecha', '-id')[:300]
    return render(request, 'custom_admin/compras_documentos.html', {
        'tipo': tipo,
        'titulo': titulo,
        'documentos': documentos,
        'proveedores': Proveedor.objects.filter(activo=True).order_by('nombre'),
    })


@login_required(login_url='login')
def compras_articulos(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        proveedor_id = request.POST.get('proveedor_id')
        proveedor = get_object_or_404(Proveedor, pk=proveedor_id)
        numero = request.POST.get('numero', '').strip()
        fecha = parse_date(request.POST.get('fecha', '').strip())
        vencimiento = parse_date(request.POST.get('vencimiento', '').strip()) if request.POST.get('vencimiento', '').strip() else None
        producto_id = request.POST.get('producto_id')
        color_id = request.POST.get('color_id')
        talle_id = request.POST.get('talle_id')
        try:
            cantidad = int(request.POST.get('cantidad', ''))
            costo = Decimal(request.POST.get('costo', '').replace(',', '.'))
        except (TypeError, ValueError, InvalidOperation):
            cantidad = 0
            costo = Decimal('-1')
        if not fecha or cantidad <= 0 or costo < 0:
            messages.error(request, 'Completá fecha, cantidad y costo válidos.')
        elif numero and DocumentoProveedor.objects.filter(proveedor=proveedor, numero=numero).exists():
            messages.error(request, 'Ya existe un documento con ese número para el proveedor.')
        else:
            producto = get_object_or_404(Producto, pk=producto_id)
            color = get_object_or_404(Color, pk=color_id)
            talle = get_object_or_404(Talle, pk=talle_id)
            subtotal = (costo * cantidad).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            with transaction.atomic():
                documento = DocumentoProveedor.objects.create(
                    proveedor=proveedor,
                    tipo='COMPRA_ARTICULOS',
                    numero=numero,
                    fecha=fecha,
                    vencimiento=vencimiento,
                    detalle='Compra de artículos',
                    total=subtotal,
                    registrado_por=request.user,
                )
                DocumentoProveedorItem.objects.create(
                    documento=documento,
                    producto=producto,
                    color=color,
                    talle=talle,
                    cantidad=cantidad,
                    costo_unitario=costo,
                    subtotal=subtotal,
                )
                stock = ProductoStock.objects.select_for_update().filter(
                    producto=producto,
                    color=color,
                    talle=talle,
                ).first()
                if stock:
                    stock.stock += cantidad
                    stock.save(update_fields=['stock'])
                else:
                    ProductoStock.objects.create(
                        producto=producto,
                        color=color,
                        talle=talle,
                        stock=cantidad,
                    )
                producto.costo_actual = costo
                producto.save(update_fields=['costo_actual'])
                MovimientoStock.objects.create(
                    producto_codigo=producto.codigo or '',
                    color_nombre=color.nombre,
                    talle_abbr=talle.abbreviation or talle.nombre,
                    delta=cantidad,
                    motivo=f'Compra proveedor {proveedor.nombre}',
                    origen='web',
                    sincronizado=True,
                )
                MovimientoProveedor.objects.create(
                    proveedor=proveedor,
                    documento=documento,
                    tipo='CARGO',
                    concepto=f'Compra de artículos {numero or documento.pk}',
                    monto=subtotal,
                )
                if vencimiento:
                    VencimientoProveedor.objects.create(
                        proveedor=proveedor,
                        documento=documento,
                        fecha_venc=vencimiento,
                        concepto=f'Compra de artículos {numero or documento.pk}',
                        monto=subtotal,
                    )
            messages.success(request, f'Se registró la compra y se sumaron {cantidad} unidades.')
            return redirect('compras_articulos')

    documentos = DocumentoProveedor.objects.select_related(
        'proveedor',
    ).filter(tipo='COMPRA_ARTICULOS').prefetch_related(
        'items__producto', 'items__color', 'items__talle',
    ).order_by('-fecha', '-id')[:300]
    return render(request, 'custom_admin/compras_articulos.html', {
        'documentos': documentos,
        'proveedores': Proveedor.objects.filter(activo=True).order_by('nombre'),
        'productos': Producto.objects.filter(esta_activo=True).order_by('nombre'),
        'colores': Color.objects.filter(esta_activo=True).order_by('nombre'),
        'talles': Talle.objects.filter(esta_activo=True).order_by('nombre'),
    })


@login_required(login_url='login')
def compras_resumen(request):
    if not request.user.is_staff:
        return redirect('inicio')
    desde = parse_date(request.GET.get('desde', '').strip()) if request.GET.get('desde', '').strip() else None
    hasta = parse_date(request.GET.get('hasta', '').strip()) if request.GET.get('hasta', '').strip() else None
    documentos = DocumentoProveedor.objects.select_related('proveedor', 'registrado_por')
    if desde:
        documentos = documentos.filter(fecha__gte=desde)
    if hasta:
        documentos = documentos.filter(fecha__lte=hasta)
    documentos = documentos.order_by('-fecha', '-id')[:500]
    totales = DocumentoProveedor.objects.all()
    if desde:
        totales = totales.filter(fecha__gte=desde)
    if hasta:
        totales = totales.filter(fecha__lte=hasta)
    totales = totales.values('tipo').annotate(total=Sum('total'))
    return render(request, 'custom_admin/compras_resumen.html', {
        'documentos': documentos,
        'totales': totales,
        'desde': request.GET.get('desde', ''),
        'hasta': request.GET.get('hasta', ''),
        'total_general': sum((row['total'] or Decimal('0')) for row in totales),
    })


@login_required(login_url='login')
def compras_saldos(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        proveedor_id = request.POST.get('proveedor_id')
        try:
            monto = Decimal(request.POST.get('monto', '').replace(',', '.'))
        except (InvalidOperation, AttributeError):
            monto = Decimal('-1')
        proveedor = get_object_or_404(Proveedor, pk=proveedor_id)
        cargos = MovimientoProveedor.objects.filter(proveedor=proveedor, tipo='CARGO').aggregate(total=Sum('monto'))['total'] or Decimal('0')
        pagos = MovimientoProveedor.objects.filter(proveedor=proveedor, tipo='PAGO').aggregate(total=Sum('monto'))['total'] or Decimal('0')
        saldo = cargos - pagos
        if monto <= 0 or monto.as_tuple().exponent < -2 or monto > saldo:
            messages.error(request, f'El pago debe ser positivo y no superar el saldo (${saldo:.2f}).')
        else:
            MovimientoProveedor.objects.create(
                proveedor=proveedor,
                tipo='PAGO',
                concepto=request.POST.get('concepto', '').strip()[:160] or 'Pago a proveedor',
                monto=monto,
            )
            messages.success(request, 'Pago registrado en la cuenta del proveedor.')
        return redirect('compras_saldos')

    proveedores = []
    for proveedor in Proveedor.objects.filter(activo=True).order_by('nombre'):
        cargos = MovimientoProveedor.objects.filter(proveedor=proveedor, tipo='CARGO').aggregate(total=Sum('monto'))['total'] or Decimal('0')
        pagos = MovimientoProveedor.objects.filter(proveedor=proveedor, tipo='PAGO').aggregate(total=Sum('monto'))['total'] or Decimal('0')
        proveedor.saldo_actual = cargos - pagos
        proveedores.append(proveedor)
    return render(request, 'custom_admin/compras_saldos.html', {'proveedores': proveedores})


@login_required(login_url='login')
def compras_exportar(request):
    if not request.user.is_staff:
        return redirect('inicio')
    documentos = DocumentoProveedor.objects.select_related('proveedor').order_by('fecha', 'proveedor__nombre')
    return workbook_response(
        'comprobantes_compra.xlsx',
        ['tipo', 'numero', 'fecha', 'vencimiento', 'proveedor', 'detalle', 'total'],
        (
            [
                documento.get_tipo_display(),
                documento.numero,
                documento.fecha,
                documento.vencimiento,
                documento.proveedor.nombre,
                documento.detalle,
                documento.total,
            ]
            for documento in documentos
        ),
        sheet_name='Compras',
    )


@login_required(login_url='login')
def mercadopago_operaciones(request):
    if not request.user.is_staff:
        return redirect('inicio')

    if request.method == 'POST':
        if not settings.MERCADO_PAGO_ACCESS_TOKEN:
            messages.error(request, 'Mercado Pago no está configurado en el servidor.')
            return redirect('mercadopago_operaciones')
        if request.POST.get('confirmar') != '1':
            messages.error(request, 'Confirmá expresamente el reintegro solicitado.')
            return redirect('mercadopago_operaciones')
        try:
            venta_pago_id = int(request.POST.get('venta_pago_id', ''))
            monto = Decimal(request.POST.get('monto', '').replace(',', '.'))
        except (TypeError, ValueError, InvalidOperation, AttributeError):
            messages.error(request, 'El pago o importe indicado no es válido.')
            return redirect('mercadopago_operaciones')
        reintegro = None
        with transaction.atomic():
            pago = get_object_or_404(
                VentaPago.objects.select_for_update().select_related('venta'),
                pk=venta_pago_id,
            )
            if pago.medio_pago not in {'MP', 'QR', 'DEBITO', 'CREDITO'} or not pago.external_payment_id.isdigit():
                messages.error(request, 'Este pago no tiene un identificador externo reintegrable.')
                return redirect('mercadopago_operaciones')
            reintegros = ReintegroMercadoPago.objects.filter(venta_pago=pago)
            if reintegros.filter(estado='PENDIENTE').exists():
                messages.error(
                    request,
                    'Hay un reintegro pendiente de conciliación para este pago. '
                    'Verificá Mercado Pago antes de solicitar otro.',
                )
                return redirect('mercadopago_operaciones')
            ya_reintegrado = reintegros.filter(estado='APROBADO').aggregate(
                total=Sum('monto'),
            )['total'] or Decimal('0')
            disponible = pago.monto - ya_reintegrado
            if monto <= 0 or monto.as_tuple().exponent < -2 or monto > disponible:
                messages.error(
                    request,
                    f'El importe debe ser positivo y no superar el disponible (${disponible:.2f}).',
                )
                return redirect('mercadopago_operaciones')
            reintegro = ReintegroMercadoPago.objects.create(
                venta_pago=pago,
                solicitado_por=request.user,
                monto=monto,
                estado='PENDIENTE',
            )

        try:
            resultado = MercadoPagoService().reintegrar_pago(
                pago.external_payment_id,
                reintegro.monto,
                reintegro.external_id,
            )
        except (ValueError, RequestException) as exc:
            reintegro.detalle = str(exc)[:240]
            reintegro.save(update_fields=['detalle'])
            messages.error(
                request,
                'No se pudo confirmar la respuesta de Mercado Pago. El reintegro quedó '
                'pendiente de conciliación; verificá la operación antes de reintentar.',
            )
        else:
            estado_mp = str(resultado.get('status') or '').lower()
            if estado_mp in {'approved', 'processed'}:
                reintegro.estado = 'APROBADO'
            elif estado_mp == 'rejected':
                reintegro.estado = 'RECHAZADO'
            reintegro.external_refund_id = str(resultado.get('id') or '')[:50]
            reintegro.detalle = estado_mp[:240]
            reintegro.save(update_fields=['estado', 'external_refund_id', 'detalle'])
            if reintegro.estado == 'APROBADO':
                messages.success(request, 'Mercado Pago confirmó el reintegro.')
            elif reintegro.estado == 'RECHAZADO':
                messages.error(request, 'Mercado Pago rechazó el reintegro.')
            else:
                messages.warning(request, 'El reintegro está pendiente de confirmación en Mercado Pago.')
        return redirect('mercadopago_operaciones')

    desde_texto = request.GET.get('desde', '').strip()
    hasta_texto = request.GET.get('hasta', '').strip()
    hoy = timezone.localdate()
    desde = parse_date(desde_texto) if desde_texto else hoy - timedelta(days=7)
    hasta = parse_date(hasta_texto) if hasta_texto else hoy
    pagos_mp = list(
        VentaPago.objects.filter(
            medio_pago__in=['MP', 'QR', 'DEBITO', 'CREDITO'],
            venta__estado='COBRADA',
            fecha__date__gte=desde,
            fecha__date__lte=hasta,
        ).select_related('venta', 'venta__cliente').prefetch_related('reintegros').order_by('-fecha')[:200]
    )
    for pago in pagos_mp:
        reintegros = list(pago.reintegros.all())
        pago.reintegrado = sum(
            (r.monto for r in reintegros if r.estado == 'APROBADO'),
            Decimal('0'),
        )
        pago.reintegro_pendiente = any(r.estado == 'PENDIENTE' for r in reintegros)
        pago.disponible = max(Decimal('0'), pago.monto - pago.reintegrado)

    operaciones = []
    api_error = ''
    if not settings.MERCADO_PAGO_ACCESS_TOKEN:
        api_error = 'Mercado Pago no está configurado en el servidor.'
    elif desde and hasta and desde <= hasta:
        inicio = timezone.make_aware(datetime.combine(desde, time.min)).isoformat()
        fin = timezone.make_aware(datetime.combine(hasta, time.max)).isoformat()
        try:
            respuesta = MercadoPagoService().buscar_pagos(inicio, fin)
        except (ValueError, RequestException) as exc:
            api_error = str(exc)
        else:
            resultados = respuesta.get('results')
            if isinstance(resultados, list):
                operaciones = [
                    {
                        'id': str(item.get('id', '')),
                        'estado': str(item.get('status', '')),
                        'fecha': str(item.get('date_created', '')),
                        'importe': item.get('transaction_amount', ''),
                        'moneda': str(item.get('currency_id', '')),
                        'medio': str(item.get('payment_method_id', '')),
                        'referencia': str(item.get('external_reference', '')),
                    }
                    for item in resultados
                    if isinstance(item, dict)
                ]
            else:
                api_error = 'Mercado Pago devolvió una lista de operaciones inválida.'

    return render(request, 'custom_admin/mercadopago_operaciones.html', {
        'pagos': pagos_mp,
        'operaciones': operaciones,
        'api_error': api_error,
        'desde': desde_texto or desde.isoformat(),
        'hasta': hasta_texto or hasta.isoformat(),
    })
