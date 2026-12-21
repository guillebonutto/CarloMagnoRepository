from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib import messages
from django.views.decorators.http import require_POST
from .models import Carrito, CarritoItem, Producto, Color, Talle, ProductoStock, Pedido, PedidoItem, Cupon
import json
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction

from .erp_services import registrar_pago_pedido


def _medio_pago_aprobado(payment):
    return {
        'credit_card': 'CREDITO',
        'debit_card': 'DEBITO',
        'prepaid_card': 'DEBITO',
        'account_money': 'MP',
    }.get(payment.get('payment_type_id'))


def get_or_create_cart(request):
    """Obtiene o crea un carrito para el usuario actual"""
    if request.user.is_authenticated:
        carrito, created = Carrito.objects.get_or_create(usuario=request.user)
    else:
        if not request.session.session_key:
            request.session.create()
        session_key = request.session.session_key
        carrito, created = Carrito.objects.get_or_create(session_key=session_key)
    
    return carrito

def get_cart_data(request):
    """Obtiene los datos del carrito en formato JSON para el navbar"""
    carrito = get_or_create_cart(request)
    items = []
    
    for item in carrito.items.select_related('producto', 'color', 'talle'):
        items.append({
            'id': item.id,
            'producto_id': item.producto.id,
            'nombre': item.producto.nombre,
            'imagen': item.producto.imagen.url if item.producto.imagen else None,
            'color': item.color.nombre,
            'color_hex': item.color.hex_code,
            'talle': item.talle.abbreviation,
            'precio': str(item.producto.precio),
            'cantidad': item.cantidad,
            'subtotal': str(item.get_subtotal()),
            'stock_disponible': item.get_stock_disponible()
        })

    return JsonResponse({
        'items': items,
        'cantidad_total': carrito.get_cantidad_total(),
        'total': str(carrito.get_total())
    })

def _pago_coincide_con_carrito(pago, carrito):
    try:
        importe = Decimal(str(pago.get('transaction_amount'))).quantize(
            Decimal('0.01')
        )
    except (InvalidOperation, TypeError):
        return False

    total_carrito = Decimal(str(carrito.get_total())).quantize(Decimal('0.01'))
    return (
        str(pago.get('external_reference', '')) == str(carrito.pk)
        and importe == total_carrito
    )


def _validar_stock_carrito(carrito):
    for item in carrito.items.select_related('producto', 'color', 'talle'):
        stock = ProductoStock.objects.filter(
            producto=item.producto,
            color=item.color,
            talle=item.talle,
        ).values_list('stock', flat=True).first()
        if stock is None or stock < item.cantidad:
            return False, (
                f"Stock insuficiente para {item.producto.nombre} "
                f"({item.color.nombre}, {item.talle.abbreviation})."
            )
    return True, ''


@require_POST
def agregar_al_carrito(request):
    """Agrega un producto al carrito"""
    try:
        data = json.loads(request.body)
        producto_id = data.get('producto_id')
        color_id = data.get('color_id')
        talle_id = data.get('talle_id')
        cantidad = int(data.get('cantidad', 1))
        
        # Validar datos
        if not all([producto_id, color_id, talle_id]):
            return JsonResponse({
                'success': False,
                'message': 'Faltan datos requeridos'
            }, status=400)
        
        # Obtener objetos
        producto = get_object_or_404(Producto, id=producto_id)
        color = get_object_or_404(Color, id=color_id)
        talle = get_object_or_404(Talle, id=talle_id)
        
        # Verificar stock disponible
        try:
            stock = ProductoStock.objects.get(
                producto=producto,
                color=color,
                talle=talle
            )
        except ProductoStock.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'No hay stock disponible para esta combinación'
            }, status=400)
        
        # Obtener o crear carrito
        carrito = get_or_create_cart(request)
        
        # Buscar si ya existe este item en el carrito
        item, created = CarritoItem.objects.get_or_create(
            carrito=carrito,
            producto=producto,
            color=color,
            talle=talle,
            defaults={'cantidad': 0}  # Iniciar en 0 para sumar después
        )
        
        # Calcular nueva cantidad
        nueva_cantidad = item.cantidad + cantidad
        
        # Verificar que no exceda el stock
        if nueva_cantidad > stock.stock:
            stock_disponible = stock.stock - item.cantidad
            if stock_disponible <= 0:
                return JsonResponse({
                    'success': False,
                    'message': f'Ya tienes el máximo disponible ({item.cantidad} unidades) en el carrito'
                }, status=400)
            return JsonResponse({
                'success': False,
                'message': f'Solo puedes agregar {stock_disponible} unidades más. Stock total: {stock.stock}'
            }, status=400)
        
        # Actualizar cantidad
        item.cantidad = nueva_cantidad
        item.save()
        
        mensaje = f'Se {"agregó" if created else "actualizó"} el producto en el carrito'
        
        return JsonResponse({
            'success': True,
            'message': mensaje,
            'cantidad_item': item.cantidad,
            'cantidad_total': carrito.get_cantidad_total(),
            'total': str(carrito.get_total())
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)

@require_POST
def actualizar_cantidad(request):
    """Actualiza la cantidad de un item en el carrito"""
    try:
        data = json.loads(request.body)
        item_id = data.get('item_id')
        cantidad = int(data.get('cantidad', 1))
        
        if cantidad < 1:
            return JsonResponse({
                'success': False,
                'message': 'La cantidad debe ser al menos 1'
            }, status=400)
        
        carrito = get_or_create_cart(request)
        item = get_object_or_404(CarritoItem, id=item_id, carrito=carrito)
        
        # Verificar stock
        stock_disponible = item.get_stock_disponible()
        if cantidad > stock_disponible:
            return JsonResponse({
                'success': False,
                'message': f'Solo hay {stock_disponible} unidades disponibles'
            }, status=400)
        
        item.cantidad = cantidad
        item.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Cantidad actualizada',
            'subtotal': str(item.get_subtotal()),
            'cantidad_total': carrito.get_cantidad_total(),
            'total': str(carrito.get_total())
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)

@require_POST
def eliminar_item_del_carrito(request):
    """Elimina un item del carrito"""
    try:
        data = json.loads(request.body)
        item_id = data.get('item_id')
        
        carrito = get_or_create_cart(request)
        item = get_object_or_404(CarritoItem, id=item_id, carrito=carrito)
        item.delete()
        
        return JsonResponse({
            'success': True,
            'message': 'Producto eliminado del carrito',
            'cantidad_total': carrito.get_cantidad_total(),
            'total': str(carrito.get_total())
        })
        
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e)
        }, status=500)

def vaciar_carrito(request):
    """Vacía el carrito completamente"""
    carrito = get_or_create_cart(request)
    carrito.items.all().delete()
    return JsonResponse({"success": True, "message": "Carrito vaciado correctamente"})

from django.urls import reverse
from django.contrib.auth.decorators import login_required
from .mercado_pago_service import MercadoPagoService
from .models import Cliente, Direccion
from django.conf import settings

@login_required(login_url='login_cliente')
def checkout_view(request):
    """Muestra la página de checkout con datos de facturación"""
    carrito = get_or_create_cart(request)
    items = carrito.items.all()
    
    if not items:
        messages.warning(request, "Tu carrito está vacío")
        return redirect('productos')
        
    try:
        cliente = Cliente.objects.get(email=request.user.email)
    except Cliente.DoesNotExist:
        cliente = Cliente.objects.create(
            nombre=request.user.first_name,
            apellidos=request.user.last_name,
            email=request.user.email,
            activado=True
        )
        
    direccion = cliente.direcciones.filter(es_predeterminada=True).first()
    if not direccion:
        direccion = cliente.direcciones.first()
            
    return render(request, 'checkout.html', {
        'carrito': carrito,
        'items': items,
        'cliente': cliente,
        'direccion': direccion,
        'total': carrito.get_total(),
        'MERCADO_PAGO_PUBLIC_KEY': settings.MERCADO_PAGO_PUBLIC_KEY,
        'MERCADO_PAGO_CONFIGURADO': bool(
            settings.MERCADO_PAGO_PUBLIC_KEY
            and settings.MERCADO_PAGO_ACCESS_TOKEN
        ),
    })

@require_POST
@login_required(login_url='login_cliente')
def iniciar_pago_mercadopago(request):
    """Crea una preferencia de Mercado Pago y redirige al usuario"""
    try:
        carrito = get_or_create_cart(request)
        items = carrito.items.all()
        
        if not items:
            return JsonResponse({"success": False, "message": "El carrito está vacío"}, status=400)

        stock_disponible, mensaje_stock = _validar_stock_carrito(carrito)
        if not stock_disponible:
            return JsonResponse(
                {"success": False, "message": mensaje_stock},
                status=409,
            )
            
        mp_service = MercadoPagoService()
        
        # Mercado Pago necesita URLs HTTPS públicas para las devoluciones.
        site_url = (
            settings.SITE_URL.strip().rstrip('/')
            or request.build_absolute_uri('/').rstrip('/')
        )
        parsed_site_url = urlsplit(site_url)
        if parsed_site_url.scheme != 'https' or not parsed_site_url.netloc:
            return JsonResponse({
                "success": False,
                "message": (
                    "Configurá SITE_URL con la URL pública HTTPS del sitio "
                    "(por ejemplo, https://tudominio.com)."
                ),
            }, status=400)

        success_url = f'{site_url}{reverse("pago_exitoso")}'
        failure_url = f'{site_url}{reverse("pago_fallido")}'
        pending_url = f'{site_url}{reverse("pago_pendiente")}'

        preference = mp_service.crear_preferencia(
            carrito, 
            items, 
            success_url, 
            failure_url, 
            pending_url,
            base_url=f'{site_url}/',
        )
        
        return JsonResponse({
            "success": True,
            "preference_id": preference.get("id"),
            "init_point": preference.get("init_point")
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JsonResponse({"success": False, "message": str(e)}, status=500)

@require_POST
@login_required(login_url='login_cliente')
def procesar_pago_tarjeta(request):
    """Procesa el pago enviado por el Card Brick"""
    try:
        data = json.loads(request.body)
        carrito = get_or_create_cart(request)
        if not carrito.items.exists():
            return JsonResponse(
                {"success": False, "message": "El carrito está vacío"},
                status=400,
            )
        stock_disponible, mensaje_stock = _validar_stock_carrito(carrito)
        if not stock_disponible:
            return JsonResponse(
                {"success": False, "message": mensaje_stock},
                status=409,
            )
        
        # Preparar los datos para la API de Mercado Pago
        payment_data = {
            "transaction_amount": float(carrito.get_total()),
            "token": data.get("token"),
            "description": f"Compra en Carlo Magno - Carrito #{carrito.id}",
            "installments": int(data.get("installments")),
            "payment_method_id": data.get("payment_method_id"),
            "issuer_id": data.get("issuer_id"),
            "payer": {
                "email": data.get("payer", {}).get("email"),
                "identification": data.get("payer", {}).get("identification"),
            },
            "external_reference": str(carrito.id),
            "statement_descriptor": "CARLOMAGNO",
        }
        
        mp_service = MercadoPagoService()
        result = mp_service.procesar_pago_tarjeta(payment_data)
        
        # Si el pago fue aprobado
        if result.get("status") == "approved":
            payment_id = str(result.get("id", ''))
            medio_pago = _medio_pago_aprobado(result)
            if (
                not payment_id.isdigit()
                or not medio_pago
                or not _pago_coincide_con_carrito(result, carrito)
            ):
                return JsonResponse({
                    "success": False,
                    "message": "No se pudo validar la confirmación del pago.",
                }, status=400)
            finalizar_compra_y_crear_pedido(
                request, 
                carrito, 
                carrito.get_total(),
                email=data.get("payer", {}).get("email"),
                mercadopago_id=payment_id,
                medio_pago=medio_pago,
            )
            return JsonResponse({"success": True})
        else:
            status_detail = result.get("status_detail", "El pago no pudo ser aprobado")
            return JsonResponse({"success": False, "message": status_detail}, status=400)
            
    except Exception as e:
        return JsonResponse({"success": False, "message": str(e)}, status=500)

def enviar_email_pedido(pedido):
    """Envía el email de confirmación de pedido"""
    subject = f'Confirmación de Pedido #{pedido.id} - Carlo Magno'
    from_email = settings.DEFAULT_FROM_EMAIL
    to = pedido.email

    # Cargar el template HTML
    html_content = render_to_string('emails/confirmacion_pedido.html', {'pedido': pedido})
    text_content = strip_tags(html_content) # Versión texto plano

    msg = EmailMultiAlternatives(subject, text_content, from_email, [to])
    msg.attach_alternative(html_content, "text/html")
    
    try:
        msg.send()
        return True
    except Exception as e:
        print(f"Error enviando email: {e}")
        return False

@transaction.atomic
def finalizar_compra_y_crear_pedido(
    request,
    carrito,
    total,
    email=None,
    nombre=None,
    direccion=None,
    mercadopago_id=None,
    medio_pago='MP',
):
    """Lógica central para convertir carrito en pedido"""
    # Si no vienen datos, intentamos sacarlos del usuario o sesión
    if not email and request.user.is_authenticated:
        email = request.user.email
        nombre = f"{request.user.first_name} {request.user.last_name}"
        # Aquí podrías buscar la dirección predeterminada del cliente
        direccion = "Dirección registrada en perfil"

    carrito_items = list(
        carrito.items.select_related('producto', 'color', 'talle').order_by('pk')
    )
    stocks = {}
    for item in carrito_items:
        stock_obj = ProductoStock.objects.select_for_update().filter(
            producto=item.producto,
            color=item.color,
            talle=item.talle,
        ).first()
        if stock_obj is None or stock_obj.stock < item.cantidad:
            raise ValueError(
                f"No hay stock suficiente para confirmar {item.producto.nombre}."
            )
        stocks[item.pk] = stock_obj

    # Crear el pedido
    pedido = Pedido.objects.create(
        usuario=request.user if request.user.is_authenticated else None,
        email=email or "cliente@ejemplo.com",
        nombre_completo=nombre or "Cliente Carlo Magno",
        direccion=direccion or "A coordinar",
        total=total,
        estado_pago='pagado',
        mercadopago_id=mercadopago_id
    )
    if mercadopago_id:
        registrar_pago_pedido(
            pedido,
            medio_pago=medio_pago,
            external_payment_id=mercadopago_id,
        )

    # Mover items del carrito al pedido
    for item in carrito_items:
        PedidoItem.objects.create(
            pedido=pedido,
            producto=item.producto,
            color=item.color,
            talle=item.talle,
            cantidad=item.cantidad,
            precio_unitario=item.producto.precio
        )
        
        stock_obj = stocks[item.pk]
        stock_obj.stock -= item.cantidad
        stock_obj.save(update_fields=['stock'])

    # Vaciar carrito
    carrito.items.all().delete()
    
    # Enviar Email
    transaction.on_commit(lambda: enviar_email_pedido(pedido))
    
    return pedido

def pago_exitoso(request):
    """Vista de retorno para pagos exitosos (MercadoPago Redirect)"""
    carrito = get_or_create_cart(request)
    mp_id = request.GET.get('payment_id') or request.GET.get('collection_id')

    if not mp_id or not mp_id.isdigit():
        return redirect('pago_fallido')

    pago = MercadoPagoService().obtener_pago(mp_id)
    if pago.get('status') in ('pending', 'in_process'):
        return redirect('pago_pendiente')
    if pago.get('status') != 'approved':
        return redirect('pago_fallido')
    medio_pago = _medio_pago_aprobado(pago)
    if not medio_pago:
        return redirect('pago_fallido')

    pedido_existente = Pedido.objects.filter(
        mercadopago_id=mp_id,
        estado_pago='pagado',
    ).first()
    if pedido_existente:
        try:
            importe_pago = Decimal(str(pago.get('transaction_amount'))).quantize(
                Decimal('0.01')
            )
        except (InvalidOperation, TypeError):
            return redirect('pago_fallido')
        if (
            importe_pago != pedido_existente.total
            or pago.get('currency_id') != 'ARS'
        ):
            return redirect('pago_fallido')
        try:
            registrar_pago_pedido(
                pedido_existente,
                medio_pago=medio_pago,
                external_payment_id=mp_id,
            )
        except ValueError:
            return redirect('pago_fallido')
    else:
        if (
            not carrito.items.exists()
            or not _pago_coincide_con_carrito(pago, carrito)
        ):
            return redirect('pago_fallido')
        finalizar_compra_y_crear_pedido(
            request,
            carrito,
            carrito.get_total(),
            mercadopago_id=mp_id,
            medio_pago=medio_pago,
        )
    
    return render(request, 'pago_exitoso.html')

def pago_fallido(request):
    """Vista de retorno para pagos fallidos"""
    return render(request, 'pago_fallido.html')

def pago_pendiente(request):
    """Vista de retorno para pagos pendientes"""
    return render(request, 'pago_pendiente.html')
