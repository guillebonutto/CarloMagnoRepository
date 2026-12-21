import base64
import json
import mimetypes
import time
import urllib.error
import urllib.request
from django.conf import settings
from django.contrib.staticfiles import finders
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from .models import Producto, ProductoColor, ProductoStock
from .views import _chomba_color_image_file

# Máximo 15 MB en base64 para la imagen del usuario (equivale a ~11 MB de imagen real)
MAX_USER_IMAGE_B64_BYTES = 15 * 1024 * 1024
ALLOWED_IMAGE_MIME_TYPES = {'image/jpeg', 'image/png', 'image/webp'}
ALLOWED_IMAGE_PREFIXES = (
    'data:image/jpeg;base64,',
    'data:image/jpg;base64,',
    'data:image/png;base64,',
    'data:image/webp;base64,',
)


def _garment_data_uri(producto, color_id=None):
    variante = None
    image_name = None
    if color_id:
        variante = (
            ProductoColor.objects
            .filter(producto=producto, color_id=color_id)
            .select_related('color')
            .first()
        )
        if variante and variante.imagen:
            with variante.imagen.open('rb') as image_file:
                image_bytes = image_file.read()
            image_name = variante.imagen.name
        else:
            color = (
                variante.color
                if variante
                else (
                    ProductoStock.objects
                    .filter(producto=producto, color_id=color_id)
                    .select_related('color')
                    .values_list('color__nombre', flat=True)
                    .first()
                )
            )
            color_name = color.nombre if variante else color
            variant_name = variante.nombre if variante else ''
            image_name = (
                _chomba_color_image_file(variant_name, color_name)
                if color_name and 'chomba' in producto.nombre.casefold()
                else None
            )
            image_path = (
                finders.find(f'images/chombas/{image_name}')
                if image_name
                else None
            )
            if image_path:
                with open(image_path, 'rb') as image_file:
                    image_bytes = image_file.read()
            else:
                image_name = None

    if not image_name and producto.imagen:
        with producto.imagen.open('rb') as image_file:
            image_bytes = image_file.read()
        image_name = producto.imagen.name

    if not image_name:
        return None

    mime_type = mimetypes.guess_type(image_name)[0]
    if mime_type not in ALLOWED_IMAGE_MIME_TYPES:
        raise ValueError('La imagen de la prenda debe ser JPG, PNG o WEBP.')

    encoded_image = base64.b64encode(image_bytes).decode('utf-8')
    return f'data:{mime_type};base64,{encoded_image}'


@csrf_exempt
def vton_generate(request):
    # Requiere que el usuario esté autenticado (devuelve JSON, no redirect)
    if not request.user.is_authenticated:
        return JsonResponse({"success": False, "message": "Debés iniciar sesión para usar el Probador Virtual."}, status=401)
    
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            user_image_b64 = data.get("user_image")
            producto_id = data.get("producto_id")
            color_id = data.get("color_id")
            
            if not user_image_b64 or not producto_id:
                return JsonResponse({"success": False, "message": "Faltan datos de imagen o producto"})

            if color_id not in (None, ''):
                try:
                    color_id = int(color_id)
                except (TypeError, ValueError):
                    return JsonResponse(
                        {"success": False, "message": "El color seleccionado no es válido."},
                        status=400,
                    )
                if color_id <= 0:
                    return JsonResponse(
                        {"success": False, "message": "El color seleccionado no es válido."},
                        status=400,
                    )
            
            # === VALIDACIONES DE SEGURIDAD ===
            # 1. Validar tipo MIME (solo imágenes reales)
            if not any(user_image_b64.startswith(prefix) for prefix in ALLOWED_IMAGE_PREFIXES):
                return JsonResponse({"success": False, "message": "Tipo de archivo no permitido. Solo JPG, PNG o WEBP."})
            
            # 2. Validar tamaño máximo del base64
            if len(user_image_b64.encode('utf-8')) > MAX_USER_IMAGE_B64_BYTES:
                return JsonResponse({"success": False, "message": "La imagen es demasiado grande. Máximo 10 MB."})
            # =================================
                
            producto = get_object_or_404(Producto, id=producto_id)
                
            api_token = getattr(settings, "WAVESPEED_API_TOKEN", "")
            if not api_token:
                return JsonResponse({"success": False, "message": "API Token de Wavespeed no configurado en settings.py"})

            try:
                garment_data_uri = _garment_data_uri(producto, color_id)
            except Exception as e:
                return JsonResponse({"success": False, "message": f"Error leyendo la imagen del producto: {str(e)}"})
            if not garment_data_uri:
                return JsonResponse(
                    {"success": False, "message": "El producto no tiene imagen para probar."}
                )
            
            # URL y headers para Wavespeed API
            url = 'https://api.wavespeed.ai/api/v3/wavespeed-ai/ai-clothes-changer'
            headers = {
                'Authorization': f'Bearer {api_token}',
                'Content-Type': 'application/json'
            }
            
            payload = json.dumps({
                "image": user_image_b64,
                "clothes_images": [garment_data_uri]
            }).encode('utf-8')
            
            # Realizar petición POST
            req = urllib.request.Request(url, data=payload, headers=headers, method='POST')
            with urllib.request.urlopen(req) as response:
                result = json.loads(response.read().decode('utf-8'))
                
            output_url = None
            
            # Revisar si Wavespeed nos dio la URL de status ("urls" -> "get")
            data_obj = result.get("data", {})
            get_url = data_obj.get("urls", {}).get("get")
            
            if get_url:
                # Iniciar Polling (esperar a que la imagen se genere)
                for _ in range(60): # Esperar hasta 120 segundos
                    time.sleep(2)
                    req_status = urllib.request.Request(get_url, headers=headers)
                    with urllib.request.urlopen(req_status) as res_status:
                        poll_res = json.loads(res_status.read().decode('utf-8'))
                        poll_data = poll_res.get("data", {})
                        status = poll_data.get("status")
                        
                        if status == "succeeded" or status == "completed" or status == "success":
                            # Buscar el output (normalmente en outputs[0] o output)
                            outputs = poll_data.get("outputs", [])
                            if outputs and isinstance(outputs, list) and len(outputs) > 0:
                                output_url = outputs[0]
                            else:
                                output_url = poll_data.get("output")
                            break
                        elif status in ["failed", "error", "canceled"]:
                            break
            
            if output_url:
                return JsonResponse({"success": True, "result_url": output_url})
            else:
                return JsonResponse({"success": False, "message": f"Respuesta inesperada de la IA: {json.dumps(result)}"})
                
        except urllib.error.HTTPError as e:
            error_body = e.read().decode('utf-8')
            return JsonResponse({"success": False, "message": f"Error HTTP {e.code}: {error_body}"})
        except Exception as e:
            return JsonResponse({"success": False, "message": str(e)})
            
    return JsonResponse({"success": False, "message": "Método no permitido"})
