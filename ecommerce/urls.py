"""
URL configuration for ecommerce project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.conf import settings
from django.conf.urls.static import static
from productos.views import producto_list, home, producto_detail
from contact.views import contact
from custom_admin import views as admin_views
from custom_admin import pos_views
from custom_admin.forms import StaffPasswordResetForm
from productos import cart_views
from productos import cliente_auth
from productos import vton_views
from django.views.generic import RedirectView
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', home, name='inicio'),
    path('productos/', producto_list, name='productos'),
    path('productos/<int:producto_id>/', producto_detail, name='producto_detail'),
    path('contacto/', contact, name='contact'),
    path('inicio/', lambda request: redirect('inicio')),
    
    # Redirección para evitar el 404 que reportaste en el admin
    path('admin/productos/category/<path:path>', RedirectView.as_view(url='/admin/productos/categoria/%(path)s', permanent=True)),

    path('panel/', admin_views.dashboard, name='dashboard'),
    path('panel/login/', admin_views.iniciar_sesion, name='login'),
    path('panel/logout/', admin_views.cerrar_sesion, name='logout'),
    path('panel/cambiar-contrasena/', admin_views.cambiar_contrasena, name='cambiar_contrasena'),
    path(
        'panel/recuperar-contrasena/',
        auth_views.PasswordResetView.as_view(
            form_class=StaffPasswordResetForm,
            template_name='custom_admin/password_reset.html',
            email_template_name='custom_admin/password_reset_email.txt',
            html_email_template_name='custom_admin/password_reset_email.html',
            subject_template_name='custom_admin/password_reset_subject.txt',
            success_url=reverse_lazy('panel_password_reset_done'),
        ),
        name='panel_password_reset',
    ),
    path(
        'panel/recuperar-contrasena/enviado/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='custom_admin/password_reset_done.html',
        ),
        name='panel_password_reset_done',
    ),
    path(
        'panel/recuperar-contrasena/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='custom_admin/password_reset_confirm.html',
            success_url=reverse_lazy('panel_password_reset_complete'),
        ),
        name='panel_password_reset_confirm',
    ),
    path(
        'panel/recuperar-contrasena/completa/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='custom_admin/password_reset_complete.html',
        ),
        name='panel_password_reset_complete',
    ),
    
    # Productos
    path('panel/productos/', admin_views.productos, name='admin_productos'),
    path('panel/productos/agregar/', admin_views.agregar_producto, name='agregar_producto'),
    path('panel/productos/<int:pk>/editar/', admin_views.editar_producto, name='editar_producto'),
    path('panel/productos/<int:pk>/detalle/', admin_views.detalle_producto, name='detalle_producto'),
    path('panel/productos/<int:pk>/eliminar/', admin_views.eliminar_producto, name='eliminar_producto'),
    path('panel/productos/<int:pk>/toggle-status/', admin_views.toggle_producto_status, name='toggle_producto_status'),
    path('panel/articulos/precios/', admin_views.articulos_precios, name='articulos_precios'),
    path(
        'panel/articulos/ajustar/<str:filtro>/',
        admin_views.articulos_ajustar_precios,
        name='articulos_ajustar_precios',
    ),
    path(
        'panel/articulos/ventas/',
        admin_views.articulos_ventas_resumen,
        name='articulos_ventas_resumen',
    ),
    path(
        'panel/articulos/stock-critico/',
        admin_views.articulos_stock_critico,
        name='articulos_stock_critico',
    ),
    path(
        'panel/articulos/exportar/',
        admin_views.articulos_exportar,
        name='articulos_exportar',
    ),
    path(
        'panel/articulos/importar/',
        admin_views.articulos_importar,
        name='articulos_importar',
    ),
    
    # Categorías
    path('panel/categorias/', admin_views.categorias, name='categorias'),
    path('panel/categorias/<int:pk>/', admin_views.detalle_categoria, name='detalle_categoria'),
    path('panel/categorias/agregar/', admin_views.agregar_categoria, name='agregar_categoria'),
    path('panel/categorias/<int:pk>/editar/', admin_views.editar_categoria, name='editar_categoria'),
    path('panel/categorias/<int:pk>/eliminar/', admin_views.eliminar_categoria, name='eliminar_categoria'),

    # Ventas, pedidos y cupones
    path('panel/ventas/', admin_views.ventas_panel, name='ventas_panel'),
    path('panel/pedidos/', admin_views.pedidos_panel, name='pedidos_panel'),
    path('panel/cupones/', admin_views.cupones_panel, name='cupones_panel'),
    path('panel/ventas/caja/', admin_views.ventas_caja, name='ventas_control_caja'),
    path(
        'panel/ventas/caja/ingresos/',
        admin_views.ventas_caja,
        {'solo_ingresos': True},
        name='ventas_ingresos',
    ),
    path('panel/ventas/prefacturas/', admin_views.ventas_prefacturas, name='ventas_prefacturas'),
    path('panel/ventas/presupuestos/', admin_views.ventas_presupuestos, name='ventas_presupuestos'),
    path('panel/ventas/preventa/', admin_views.ventas_preventa, name='ventas_preventa'),
    path(
        'panel/ventas/reparto/',
        admin_views.ventas_reparto,
        name='ventas_reparto',
    ),
    path(
        'panel/ventas/reparto/exportar/',
        admin_views.ventas_reparto_exportar,
        name='ventas_reparto_exportar',
    ),
    path(
        'panel/ventas/nota/<str:tipo>/',
        admin_views.ventas_emitir_nota,
        name='ventas_emitir_nota',
    ),
    path('panel/ventas/exportar/', admin_views.ventas_exportar, name='ventas_exportar'),
    path('panel/ventas/importar/', admin_views.ventas_importar, name='ventas_importar'),
    path(
        'panel/ventas/mercado-pago/',
        admin_views.mercadopago_operaciones,
        name='mercadopago_operaciones',
    ),

    # Compras
    path(
        'panel/compras/documentos/',
        admin_views.compras_documentos,
        {'tipo': 'COMPROBANTE'},
        name='compras_documentos',
    ),
    path(
        'panel/compras/documentos/<str:tipo>/',
        admin_views.compras_documentos,
        name='compras_documentos_tipo',
    ),
    path('panel/compras/articulos/', admin_views.compras_articulos, name='compras_articulos'),
    path('panel/compras/resumen/', admin_views.compras_resumen, name='compras_resumen'),
    path('panel/compras/saldos/', admin_views.compras_saldos, name='compras_saldos'),
    path('panel/compras/exportar/', admin_views.compras_exportar, name='compras_exportar'),
    
    # Colores
    path('panel/colores/', admin_views.colores, name='colores'),
    path('panel/colores/agregar/', admin_views.agregar_color, name='agregar_color'),
    path('panel/colores/<int:pk>/editar/', admin_views.editar_color, name='editar_color'),
    path('panel/colores/<int:pk>/eliminar/', admin_views.eliminar_color, name='eliminar_color'),
    
    # Marcas
    path('panel/marcas/', admin_views.marcas, name='marcas'),
    path('panel/marcas/agregar/', admin_views.agregar_marca, name='agregar_marca'),
    path('panel/marcas/<int:pk>/editar/', admin_views.editar_marca, name='editar_marca'),
    path('panel/marcas/<int:pk>/eliminar/', admin_views.eliminar_marca, name='eliminar_marca'),

    # Talles
    path('panel/talles/', admin_views.talles, name='talles'),
    path('panel/talles/agregar/', admin_views.agregar_talle, name='agregar_talle'),
    path('panel/talles/<int:pk>/editar/', admin_views.editar_talle, name='editar_talle'),
    path('panel/talles/<int:pk>/eliminar/', admin_views.eliminar_talle, name='eliminar_talle'),

    # Cortes
    path('panel/cortes-calces/', admin_views.cortes_calces, name='cortes_calces'),
    path('panel/estilos/', admin_views.estilos, name='estilos'),
    path('panel/calces/', admin_views.calces, name='calces'),
    path('panel/estilos/agregar/', admin_views.agregar_estilo, name='agregar_estilo'),
    path('panel/estilos/<int:pk>/editar/', admin_views.editar_estilo, name='editar_estilo'),
    path('panel/estilos/<int:pk>/eliminar/', admin_views.eliminar_estilo, name='eliminar_estilo'),

    # Tipos de tela
    path('panel/tipos/', admin_views.tipos, name='tipos'),
    path('panel/tipos/agregar/', admin_views.agregar_tipo, name='agregar_tipo'),
    path('panel/tipos/<int:pk>/editar/', admin_views.editar_tipo, name='editar_tipo'),
    path('panel/tipos/<int:pk>/eliminar/', admin_views.eliminar_tipo, name='eliminar_tipo'),

    # Clientes
    path('panel/clientes/', admin_views.clientes, name='clientes'),
    path('panel/clientes/saldos/', admin_views.clientes_saldos, name='clientes_saldos'),
    path('panel/clientes/importar/', admin_views.clientes_importar, name='clientes_importar'),
    path('panel/clientes/exportar/', admin_views.clientes_exportar, name='clientes_exportar'),
    path('panel/proveedores/', admin_views.proveedores_panel, name='proveedores_panel'),
    path('panel/vendedores-tarjetas/', admin_views.vendedores_tarjetas_panel, name='vendedores_tarjetas_panel'),
    path('panel/caja-promos/', admin_views.caja_promos_panel, name='caja_promos_panel'),
    path('panel/clientes/agregar/', admin_views.agregar_cliente, name='agregar_cliente'),
    path('panel/clientes/<int:pk>/editar/', admin_views.editar_cliente, name='editar_cliente'),
    path('panel/clientes/<int:pk>/eliminar/', admin_views.eliminar_cliente, name='eliminar_cliente'),

    # Direccioneses
    path('panel/direcciones/', admin_views.direcciones, name='direcciones'),
    path('panel/direcciones/agregar/', admin_views.agregar_direccion, name='agregar_direccion'),
    path('panel/direcciones/<int:pk>/editar/', admin_views.editar_direccion, name='editar_direccion'),
    path('panel/direcciones/<int:pk>/eliminar/', admin_views.eliminar_direccion, name='eliminar_direccion'),

    # ========== AUTENTICACIÓN DE CLIENTES (NUEVO) ==========
    path('registro/', cliente_auth.registro_cliente, name='registro_cliente'),
    path('login/', cliente_auth.login_cliente, name='login_cliente'),
    path('logout/', cliente_auth.logout_cliente, name='logout_cliente'),
    path('perfil/', cliente_auth.perfil_cliente, name='perfil_cliente'),
    path('perfil/editar/', cliente_auth.editar_perfil, name='editar_perfil'),

    # ===== RECUPERACIÓN DE CONTRASEÑA (Django built-in, token HMAC seguro) =====
    path('password/reset/',
        auth_views.PasswordResetView.as_view(
            template_name='password_reset.html',
            email_template_name='email/password_reset_email.txt',
            html_email_template_name='email/password_reset_email.html',
            subject_template_name='email/password_reset_subject.txt',
        ),
        name='password_reset'),
    path('password/reset/enviado/',
        auth_views.PasswordResetDoneView.as_view(
            template_name='password_reset_done.html'),
        name='password_reset_done'),
    path('password/reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(
            template_name='password_reset_confirm.html'),
        name='password_reset_confirm'),
    path('password/reset/completo/',
        auth_views.PasswordResetCompleteView.as_view(
            template_name='password_reset_complete.html'),
        name='password_reset_complete'),
    # path('perfil/direccion/agregar/', cliente_auth.agregar_direccion, name='agregar_direccion'),
    # path('perfil/direccion/<int:direccion_id>/editar/', cliente_auth.editar_direccion, name='editar_direccion'),
    # path('perfil/direccion/<int:direccion_id>/eliminar/', cliente_auth.eliminar_direccion, name='eliminar_direccion'),
    
    # URLs del Carrito
    path('carrito/data/', cart_views.get_cart_data, name='cart_data'),
    path('carrito/agregar/', cart_views.agregar_al_carrito, name='agregar_al_carrito'),
    path('carrito/actualizar/', cart_views.actualizar_cantidad, name='actualizar_cantidad'),
    path('carrito/eliminar/', cart_views.eliminar_item_del_carrito, name='eliminar_item_del_carrito'),
    path('carrito/vaciar/', cart_views.vaciar_carrito, name='vaciar_carrito'),
    path('checkout/', cart_views.checkout_view, name='checkout'),
    path('carrito/iniciar-pago-mp/', cart_views.iniciar_pago_mercadopago, name='iniciar_pago_mercadopago'),
    path('carrito/procesar-pago-tarjeta/', cart_views.procesar_pago_tarjeta, name='procesar_pago_tarjeta'),
    path('pago/exitoso/', cart_views.pago_exitoso, name='pago_exitoso'),
    path('pago/fallido/', cart_views.pago_fallido, name='pago_fallido'),
    path('pago/pendiente/', cart_views.pago_pendiente, name='pago_pendiente'),

    # API de Inteligencia Artificial (Virtual Try-On)
    path('api/vton/', vton_views.vton_generate, name='vton_generate'),


    # Stock
    path('panel/stock/', admin_views.stock, name='stock'),
    path('panel/stock/recepcion/', admin_views.recibir_stock, name='recibir_stock'),
    path('panel/stock/<int:pk>/editar/', admin_views.editar_stock, name='editar_stock'),
    path('panel/stock/api/color/agregar/', admin_views.api_agregar_color, name='api_agregar_color'),
    path('panel/stock/api/marca/agregar/', admin_views.api_agregar_marca_recepcion, name='api_agregar_marca_recepcion'),
    path('panel/stock/api/calce/agregar/', admin_views.api_agregar_calce, name='api_agregar_calce'),
    path('panel/stock/api/corte-calce/agregar/', admin_views.api_agregar_corte_calce, name='api_agregar_corte_calce'),
    path('panel/stock/api/talle/agregar/', admin_views.api_agregar_talle, name='api_agregar_talle'),
    path('panel/stock/api/estilo/agregar/', admin_views.api_agregar_estilo, name='api_agregar_estilo'),
    path('panel/stock/api/tipo/agregar/', admin_views.api_agregar_tipo, name='api_agregar_tipo'),
    path('panel/stock/api/producto/crear-rapido/', admin_views.api_crear_producto_rapido, name='api_crear_producto_rapido'),
    path('panel/stock/api/modificar/', admin_views.api_modificar_stock, name='api_modificar_stock'),
    path('panel/stock/api/actualizar-cantidades/', admin_views.api_actualizar_stock_recepcion, name='api_actualizar_stock_recepcion'),
    path('panel/stock/api/deshacer/', admin_views.api_deshacer_stock, name='api_deshacer_stock'),
    path('panel/stock/api/sumar-bloque/', admin_views.api_sumar_stock_bloque, name='api_sumar_stock_bloque'),

    # Etiquetas (Xprinter XP-365B 50x25mm)
    path('panel/etiquetas/', admin_views.imprimir_etiquetas, name='imprimir_etiquetas'),
    path('panel/etiquetas/api/imprimir/', admin_views.api_imprimir_etiquetas_directo, name='api_imprimir_etiquetas_directo'),
    path('panel/etiquetas/api/actualizar-codigo/', admin_views.api_actualizar_codigo_producto, name='api_actualizar_codigo_producto'),
    path('panel/etiquetas/api/renovar-todos/', admin_views.api_renovar_todos_codigos, name='api_renovar_todos_codigos'),
    path('health/', admin_views.health_check, name='health_check'),
    path('importar-datos-maestros/', admin_views.importar_datos_maestros, name='importar_datos'),
    # API de sincronización offline/online (.exe <-> Web)
    path('api/sync/push/', __import__('custom_admin.sync_views', fromlist=['api_sync_push']).api_sync_push, name='api_sync_push'),
    path('api/sync/pull/', __import__('custom_admin.sync_views', fromlist=['api_sync_pull']).api_sync_pull, name='api_sync_pull'),
    path('api/sync/catalogo/', __import__('custom_admin.sync_views', fromlist=['api_sync_catalogo']).api_sync_catalogo, name='api_sync_catalogo'),
    path('api/sync/catalogo/crear/', __import__('custom_admin.sync_views', fromlist=['api_sync_catalogo_create']).api_sync_catalogo_create, name='api_sync_catalogo_create'),
    path('api/sync/pos/', __import__('custom_admin.sync_views', fromlist=['api_sync_pos']).api_sync_pos, name='api_sync_pos'),

    # POS web en vivo (consulta la BD principal, sin archivos SQLite locales)
    path('pos/', pos_views.pos_app, name='pos_app'),
    path('pos/api/catalogo/', pos_views.api_catalogo, name='pos_api_catalogo'),
    path('pos/api/clientes/', pos_views.api_clientes, name='pos_api_clientes'),
    path('pos/api/resumen/', pos_views.api_resumen, name='pos_api_resumen'),
    path('pos/api/ventas/', pos_views.api_registrar_venta, name='pos_api_ventas'),
    path('pos/api/mercado-pago/tarjeta/', pos_views.api_cobrar_tarjeta_mercado_pago, name='pos_api_mp_tarjeta'),
    path('pos/api/mercado-pago/qr/', pos_views.api_crear_pago_qr, name='pos_api_mp_qr'),
    path('pos/api/mercado-pago/qr/confirmar/', pos_views.api_confirmar_pago_qr, name='pos_api_mp_qr_confirmar'),
    path('pos/api/mercado-pago/preferencia/', pos_views.api_preferencia_mercado_pago, name='pos_api_mp_preferencia'),
    path('pos/api/mercado-pago/confirmar/', pos_views.api_confirmar_pago_mercado_pago, name='pos_api_mp_confirmar'),
    path('pos/api/caja/', pos_views.api_caja, name='pos_api_caja'),
    path('pos/api/caja/registrar/', pos_views.api_caja_registrar, name='pos_api_caja_registrar'),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
