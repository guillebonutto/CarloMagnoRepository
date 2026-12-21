import colorsys
import re
import unicodedata

from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render, get_object_or_404
from .models import (
    Producto,
    ProductoStock,
    ProductoTalleMedida,
    Categoria,
    Color,
    Talle,
    Marca,
)
from .cache_keys import (
    PRODUCT_LIST_FILTERS_CACHE_KEY,
    PRODUCT_LIST_FILTERS_CACHE_TIMEOUT,
)

CHOMBA_COLOR_IMAGE_FILES = {
    'negro': 'negro.png',
    'gris oscuro rayado': 'gris-oscuro-rayado.png',
    'gris melange': 'gris-melange.png',
    'turquesa azul marino': 'turquesa-azul-marino.png',
    'turquesa': 'turquesa-azul-marino.png',
    'celeste aqua': 'celeste-aqua.png',
    'azul marino': 'azul-marino.png',
    'azul': 'azul-marino.png',
    'gris medio': 'gris-medio.png',
    'gris': 'gris-medio.png',
    'mostaza ocre': 'mostaza-ocre.png',
    'azul francia': 'azul-francia.png',
    'azul melange': 'azul-melange.png',
    'celeste claro': 'celeste-claro.png',
    'celeste': 'celeste-claro.png',
    'lavanda lila': 'lavanda-lila.png',
    'lavanda': 'lavanda-lila.png',
    'lila': 'lavanda-lila.png',
    'morado': 'lavanda-lila.png',
    'salmon rosa pastel': 'salmon-rosa-pastel.png',
    'salmon': 'salmon-rosa-pastel.png',
    'rosa pastel': 'salmon-rosa-pastel.png',
    'rosa claro pastel': 'salmon-rosa-pastel.png',
    'verde blanco listado': 'verde-blanco-listado.png',
    'verde con rallas blancas': 'verde-blanco-listado.png',
    'verde con rayas blancas': 'verde-blanco-listado.png',
    'azul oscuro': 'azul-oscuro.png',
    'blanco': 'blanco.png',
    'gris claro': 'gris-melange.png',
    'beige': 'mostaza-ocre.png',
}

CHOMBA_FANTASIA_COLOR_IMAGE_FILES = {
    'gris': 'gris-oscuro-rayado.png',
    'verde': 'verde-blanco-listado.png',
}


def _chomba_color_image_file(*color_names):
    for color_name in color_names:
        if not color_name:
            continue
        normalized_name = unicodedata.normalize('NFKD', color_name)
        normalized_name = ''.join(
            character
            for character in normalized_name
            if not unicodedata.combining(character)
        ).casefold()
        is_fantasia = bool(re.search(r'\bfantasia\b', normalized_name))
        normalized_name = re.split(
            r'\bfantasia\b|[·|]', normalized_name, maxsplit=1
        )[0]
        normalized_name = re.sub(r'[^a-z0-9]+', ' ', normalized_name).strip()
        image_name = (
            CHOMBA_FANTASIA_COLOR_IMAGE_FILES.get(normalized_name)
            if is_fantasia
            else None
        )
        image_name = image_name or CHOMBA_COLOR_IMAGE_FILES.get(normalized_name)
        if image_name:
            return image_name
    return None


def _chomba_color_image(*color_names):
    image_name = _chomba_color_image_file(*color_names)
    return f'images/chombas/{image_name}' if image_name else None


def _chomba_color_swatch(*color_names):
    image_name = _chomba_color_image_file(*color_names)
    return f'images/chombas/swatches/{image_name}' if image_name else None


def sort_color_rainbow(color):
    """
    Orden lógico premium para filtros de color en indumentaria masculina.
    """
    try:
        hex_code = str(color.hex_code).lstrip('#').upper()
        if len(hex_code) == 3:
            hex_code = ''.join(c * 2 for c in hex_code)

        r = int(hex_code[0:2], 16) / 255.0
        g = int(hex_code[2:4], 16) / 255.0
        b = int(hex_code[4:6], 16) / 255.0

        h, l, s = colorsys.rgb_to_hls(r, g, b)

        # Neutros (blanco, beige, grises)
        is_neutral = (s < 0.18) or (l < 0.15) or (l > 0.87)

        if is_neutral:
            if l > 0.58:      # Blancos y claros
                return (0, -l, 0)           # Grupo 0: Neutros Claros
            else:             # Grises y Negro
                return (5, -l, 0)           # Grupo 5: Neutros Oscuros (al final)

        # ====================== COLORES CROMÁTICOS ======================
        # Orden: Cálidos → Verdes → Celeste → Azul

        if h < 0.085 or h > 0.92:           # Rojo / Bordo
            hue_group = 1
        elif h < 0.20:                      # Naranja / Amarillo / Camel
            hue_group = 2
        elif h < 0.45:                      # Verdes (incluido Verde Militar)
            hue_group = 3
        elif h < 0.60:                      # CELESTE ← Aquí lo forzamos
            hue_group = 4
        elif h < 0.80:                      # Azul
            hue_group = 5
        else:                               # Rosa fuerte / Violeta
            hue_group = 6

        return (2, hue_group, -l)   # Grupo 2 = Colores cromáticos

    except Exception:
        return (6, 0, 0)


def _product_list_filter_options():
    options = cache.get(PRODUCT_LIST_FILTERS_CACHE_KEY) if settings.DEBUG else None
    if options is not None:
        return options

    from django.db.models import Max, Min

    price_range = Producto.objects.filter(esta_activo=True).aggregate(
        minimo=Min('precio'),
        maximo=Max('precio'),
    )
    options = {
        'categorias': list(Categoria.objects.all()),
        'colores': list(Color.objects.filter(esta_activo=True)),
        'talles': list(Talle.objects.filter(esta_activo=True)),
        'marcas': list(Marca.objects.all()),
        'precio_min_db': int(price_range['minimo'] or 0),
        'precio_max_db': int(price_range['maximo'] or 0),
    }
    options['colores'].sort(key=sort_color_rainbow)

    if settings.DEBUG:
        cache.set(
            PRODUCT_LIST_FILTERS_CACHE_KEY,
            options,
            timeout=PRODUCT_LIST_FILTERS_CACHE_TIMEOUT,
        )
    return options


def home(request):
    # Traemos los productos más recientes y activos (Estilo Novedades de Shein)
    novedades = Producto.objects.filter(esta_activo=True).select_related('categoria', 'marca').order_by('-id')[:20]
    categorias_principales = Categoria.objects.all()[:8] # Accesos rápidos
    
    return render(request, 'index.html', {
        'novedades': novedades,
        'categorias_principales': categorias_principales
    })

def producto_list(request):
    filter_options = _product_list_filter_options()
    categoria_ids = request.GET.getlist('categoria')
    color_id = request.GET.get('color')
    talle_id = request.GET.get('talle')
    marca_id = request.GET.get('marca')
    min_price = request.GET.get('min_price')
    max_price = request.GET.get('max_price')
    
    categorias = filter_options['categorias']
    colores = filter_options['colores']
    talles = filter_options['talles']
    marcas = filter_options['marcas']
    
    productos = Producto.objects.filter(esta_activo=True).select_related('categoria')
    
    # Filtrar por categorías (incluyendo subcategorías recursivamente)
    all_cat_ids = set()
    if categoria_ids:
        all_cat_ids = set([int(cid) for cid in categoria_ids if cid.isdigit()])
        category_children = {}
        for categoria in categorias:
            if categoria.parent_id is not None:
                category_children.setdefault(categoria.parent_id, []).append(categoria.id)

        curr_ids = all_cat_ids.copy()
        for _ in range(3):
            next_ids = {
                child_id
                for parent_id in curr_ids
                for child_id in category_children.get(parent_id, ())
            }
            if not next_ids: break
            all_cat_ids.update(next_ids)
            curr_ids = next_ids
        
        productos = productos.filter(categoria_id__in=all_cat_ids)
    
    # Filtrar por color
    if color_id:
        productos = productos.filter(stock_items__color_id=color_id).distinct()
    
    # Filtrar por talle
    if talle_id:
        productos = productos.filter(stock_items__talle_id=talle_id).distinct()
    
    # Filtrar por marca
    if marca_id:
        productos = productos.filter(marca_id=marca_id)

    # Filtrar por precio
    if min_price:
        productos = productos.filter(precio__gte=min_price)
    if max_price:
        productos = productos.filter(precio__lte=max_price)

    precio_min_db = filter_options['precio_min_db']
    precio_max_db = filter_options['precio_max_db']
    
    # Determinar qué colores y talles tienen stock disponible REAL (filtrado por el resto de los filtros)
    base_productos = Producto.objects.filter(esta_activo=True)
    if all_cat_ids:
        base_productos = base_productos.filter(categoria_id__in=all_cat_ids)
    if marca_id:
        base_productos = base_productos.filter(marca_id=marca_id)
    if min_price:
        base_productos = base_productos.filter(precio__gte=min_price)
    if max_price:
        base_productos = base_productos.filter(precio__lte=max_price)
    
    variantes_con_stock = ProductoStock.objects.filter(
        stock__gt=0,
        producto__in=base_productos,
    ).order_by().values_list('color_id', 'talle_id').distinct()
    colores_con_stock = {color_id for color_id, _ in variantes_con_stock}
    talles_con_stock = {talle_id for _, talle_id in variantes_con_stock}
    
    # Mapeo Maestro UX/UI Premium - Estructura completa y visible
    MASTER_GROUPS = {
        'SUPERIORES': {
            'Camisas': ['camisa'],
            'Remeras': ['remera'],
            'Chombas': ['chomba'],
            'Sweaters & Chalecos': ['sweater', 'polera', 'pullover', 'chaleco']
        },
        'INFERIORES': {
            'Pantalones & Jeans': ['pantalón', 'pantalon', 'gabardina', 'chino', 'lino', 'jean'],
            'Bermudas & Joggers': ['bermuda', 'jogger']
        },
        'SACOS Y ABRIGOS': {
            'Sacos & Blazers': ['saco', 'blazer', 'ambo', 'traje'],
            'Camperas': ['campera', 'pilotin', 'impermeable']
        },
        'ACCESORIOS': {
            'Cintos': ['cinto'],
            'Corbatas & Pañuelos': ['corbata', 'pañuelo', 'pasador', 'pisa corbata'],
            'Gemelos & Complementos': ['mancuernilla', 'gemelos'], # Quitamos 'accesorios' para que no sea tan broad
            'Medias & Ropa Interior': ['media', 'bóxer', 'boxer']
        },
        'REGALOS': {
            'Gift Cards': ['gift card'],
            'Kits & Otros': ['kit', 'regalo']
        }
    }

    # Agrupar categorías reales según el mapeo
    categorias_grouped_list = []
    mapped_cat_ids = set()
    
    # Convertir categoria_ids a enteros para comparar fácilmente
    selected_cat_ints = [int(cid) for cid in categoria_ids if cid.isdigit()]
    
    for group_name, subgroups in MASTER_GROUPS.items():
        group_subgroups = {}
        group_is_active = False
        
        for subgroup_name, keywords in subgroups.items():
            # Mostramos todas las categorías que coincidan con los keywords, tengan productos o no
            matching_cats = [c for c in categorias if any(k in c.nombre.lower() for k in keywords)]
            if matching_cats:
                group_subgroups[subgroup_name] = matching_cats
                if any(c.id in selected_cat_ints for c in matching_cats):
                    group_is_active = True
                for c in matching_cats:
                    mapped_cat_ids.add(c.id)
        
        if group_subgroups:
            categorias_grouped_list.append({
                'name': group_name,
                'subgroups': group_subgroups,
                'is_active': group_is_active
            })

    # Sección VARIOS: para todo lo que no entró en el mapeo principal
    varios_subgroups = {}
    varios_is_active = False
    for c in categorias:
        if c.id not in mapped_cat_ids and c.nombre.lower() not in ['inicio', 'cat1']:
            varios_subgroups[c.nombre] = [c]
            if c.id in selected_cat_ints:
                varios_is_active = True
    
    if varios_subgroups:
        categorias_grouped_list.append({
            'name': 'VARIOS',
            'subgroups': varios_subgroups,
            'is_active': varios_is_active
        })
    
    # El filtrado de categorías ya se realizó arriba. Eliminamos la duplicación.
    
    return render(request, 'producto.html', {
        'productos': productos,
        'categorias_grouped': categorias_grouped_list,
        'colores': colores,
        'talles': talles,
        'marcas': marcas,
        'selected_categorias': categoria_ids,
        'selected_color': color_id,
        'selected_talle': talle_id,
        'selected_marca': marca_id,
        'selected_min_price': min_price,
        'selected_max_price': max_price,
        'precio_min_db': precio_min_db,
        'precio_max_db': precio_max_db,
        'colores_con_stock': list(colores_con_stock),
        'talles_con_stock': list(talles_con_stock),
    })

def producto_detail(request, producto_id):
    producto = get_object_or_404(
        Producto.objects.select_related('categoria', 'marca').prefetch_related('stock_items'),
        id=producto_id
    )
    stock_items = list(
        producto.stock_items.select_related('color', 'talle').filter(stock__gt=0)
    )
    
    # Obtener colores y talles disponibles y ordenar con la función mejorada
    colores_por_id = {item.color_id: item.color for item in stock_items}
    colores_disponibles = list(colores_por_id.values())
    colores_disponibles.sort(key=sort_color_rainbow)
    variantes_por_color = {
        variante.color_id: variante
        for variante in producto.variantes_color.select_related('color')
    }
    talles_por_color = {}
    talles_por_id = {}
    for item in stock_items:
        talles_por_color.setdefault(item.color_id, set()).add(str(item.talle_id))
        talles_por_id[item.talle_id] = item.talle

    opciones_color = [
        {
            'color': color,
            'talles_ids': sorted(talles_por_color[color.pk]),
            'nombre': (
                variantes_por_color[color.pk].nombre
                if color.pk in variantes_por_color
                and variantes_por_color[color.pk].nombre
                else color.nombre
            ),
            'imagen': (
                variantes_por_color[color.pk].imagen
                if color.pk in variantes_por_color
                and variantes_por_color[color.pk].imagen
                else None
            ),
            'imagen_static': (
                _chomba_color_image(
                    (
                        variantes_por_color[color.pk].nombre
                        if color.pk in variantes_por_color
                        else ''
                    ),
                    color.nombre,
                )
                if 'chomba' in producto.nombre.casefold()
                and (
                    color.pk not in variantes_por_color
                    or not variantes_por_color[color.pk].imagen
                )
                else None
            ),
            'swatch_static': (
                _chomba_color_swatch(
                    (
                        variantes_por_color[color.pk].nombre
                        if color.pk in variantes_por_color
                        else ''
                    ),
                    color.nombre,
                )
                if 'chomba' in producto.nombre.casefold()
                else None
            ),
        }
        for color in colores_disponibles
    ]
    
    talles_disponibles = sorted(
        talles_por_id.values(),
        key=lambda talle: (talle.order, talle.abbreviation),
    )
    medidas_por_talle = {
        medida.talle_id: medida
        for medida in ProductoTalleMedida.objects.filter(
            producto=producto,
            talle_id__in=talles_por_id,
        )
    }
    talles_con_medidas = [
        {
            'talle': talle,
            'ancho_pecho_cm': (
                medidas_por_talle[talle.pk].ancho_pecho_cm
                if talle.pk in medidas_por_talle
                else None
            ),
            'largo_cm': (
                medidas_por_talle[talle.pk].largo_cm
                if talle.pk in medidas_por_talle
                else None
            ),
        }
        for talle in talles_disponibles
    ]
    
    return render(request, 'producto_detail.html', {
        'producto': producto,
        'stock_items': stock_items,
        'colores_disponibles': colores_disponibles,
        'opciones_color': opciones_color,
        'talles_disponibles': talles_disponibles,
        'talles_con_medidas': talles_con_medidas,
    })