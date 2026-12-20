from decimal import Decimal
from urllib.parse import quote

import mercadopago
import requests
from django.conf import settings

class MercadoPagoService:
    def __init__(self):
        access_token = settings.MERCADO_PAGO_ACCESS_TOKEN.strip()
        if not access_token:
            raise ValueError(
                'Falta configurar MERCADO_PAGO_ACCESS_TOKEN en el entorno.'
            )
        self.sdk = mercadopago.SDK(access_token)

    def _api_request(self, method, path, *, params=None, payload=None, idempotency_key=None):
        headers = {
            'Authorization': f'Bearer {settings.MERCADO_PAGO_ACCESS_TOKEN}',
            'Content-Type': 'application/json',
        }
        if idempotency_key:
            headers['X-Idempotency-Key'] = str(idempotency_key)

        response = requests.request(
            method,
            f'https://api.mercadopago.com{path}',
            headers=headers,
            params=params,
            json=payload,
            timeout=(5, 20),
        )
        try:
            response_data = response.json()
        except ValueError as exc:
            raise ValueError('Mercado Pago devolvió una respuesta inválida.') from exc
        if not isinstance(response_data, dict):
            raise ValueError('Mercado Pago devolvió una respuesta inválida.')

        if not response.ok:
            detail = response_data.get('message') or response_data.get('error')
            causes = response_data.get('cause')
            if not detail and isinstance(causes, list) and causes:
                detail = causes[0].get('description')
            raise ValueError(detail or 'Mercado Pago no pudo procesar la solicitud.')
        return response_data

    def crear_qr_pos(
        self,
        external_pos_id,
        external_reference,
        total,
        descripcion,
        expiration_date,
    ):
        collector = self._api_request('GET', '/users/me')
        collector_id = collector.get('id')
        if not collector_id:
            raise ValueError('Mercado Pago no devolvió el identificador de la cuenta.')

        payload = {
            'external_reference': str(external_reference),
            'title': 'Venta POS Carlo Magno',
            'description': descripcion[:256],
            'expiration_date': expiration_date,
            'total_amount': float(total),
            'items': [{
                'sku_number': str(external_reference),
                'title': 'Venta POS Carlo Magno',
                'description': descripcion[:256],
                'unit_price': float(Decimal(str(total))),
                'quantity': 1,
                'unit_measure': 'unit',
                'total_amount': float(Decimal(str(total))),
            }],
        }
        pos_id = quote(str(external_pos_id), safe='')
        result = self._api_request(
            'POST',
            f'/instore/orders/qr/seller/collectors/{collector_id}/pos/{pos_id}/qrs',
            payload=payload,
            idempotency_key=external_reference,
        )
        if not result.get('qr_data') or not result.get('in_store_order_id'):
            raise ValueError('Mercado Pago no devolvió los datos del código QR.')
        return result

    def buscar_pagos_qr(self, external_reference):
        return self._api_request(
            'GET',
            '/v1/payments/search',
            params={
                'sort': 'date_created',
                'criteria': 'desc',
                'external_reference': str(external_reference),
                'range': 'date_created',
                'begin_date': 'NOW-1DAYS',
                'end_date': 'NOW',
            },
        )

    def buscar_pagos(self, desde, hasta, *, limit=50):
        return self._api_request(
            'GET',
            '/v1/payments/search',
            params={
                'sort': 'date_created',
                'criteria': 'desc',
                'range': 'date_created',
                'begin_date': desde,
                'end_date': hasta,
                'limit': min(max(int(limit), 1), 100),
                'offset': 0,
            },
        )

    def reintegrar_pago(self, payment_id, monto, idempotency_key):
        payment_id = str(payment_id)
        if not payment_id.isdigit():
            raise ValueError('El identificador del pago de Mercado Pago no es válido.')
        amount = Decimal(str(monto)).quantize(Decimal('0.01'))
        if amount <= 0:
            raise ValueError('El importe del reintegro debe ser mayor que cero.')
        return self._api_request(
            'POST',
            f'/v1/payments/{quote(payment_id, safe="")}/refunds',
            payload={'amount': float(amount)},
            idempotency_key=idempotency_key,
        )

    def crear_preferencia_pos(
        self,
        total,
        external_reference,
        descripcion,
        success_url,
        failure_url,
        pending_url,
    ):
        preference_data = {
            "items": [{
                "id": str(external_reference),
                "title": f"Venta POS: {descripcion[:200]}",
                "quantity": 1,
                "unit_price": round(float(total), 2),
                "currency_id": "ARS",
            }],
            "back_urls": {
                "success": success_url,
                "failure": failure_url,
                "pending": pending_url,
            },
            "auto_return": "approved",
            "external_reference": str(external_reference),
            "statement_descriptor": "CARLOMAGNO",
        }
        response = self.sdk.preference().create(preference_data)
        if response["status"] >= 400:
            message = response["response"].get(
                "message",
                "Mercado Pago no pudo crear la preferencia.",
            )
            raise ValueError(message)
        return response["response"]

    def obtener_pago(self, payment_id):
        response = self.sdk.payment().get(payment_id)
        if response["status"] >= 400:
            message = response["response"].get(
                "message",
                "Mercado Pago no pudo consultar el pago.",
            )
            raise ValueError(message)
        return response["response"]

    def crear_preferencia(self, carrito, items, success_url, failure_url, pending_url, base_url=None):
        """
        Crea una preferencia de pago en Mercado Pago basada en el carrito.
        """
        items_data = []
        for item in items:
            img_url = None
            if item.producto.imagen and base_url:
                img_url = f"{base_url.rstrip('/')}{item.producto.imagen.url}"
            elif item.producto.imagen:
                img_url = item.producto.imagen.url

            items_data.append({
                "id": str(item.producto.id),
                "title": f"{item.producto.nombre} ({item.color.nombre}, {item.talle.abbreviation})",
                "quantity": item.cantidad,
                "unit_price": round(float(item.producto.precio), 2),
                "currency_id": "ARS",
                "picture_url": img_url,
            })

        preference_data = {
            "items": items_data,
            "back_urls": {
                "success": success_url,
                "failure": failure_url,
                "pending": pending_url
            },
            "auto_return": "approved",
            "external_reference": str(carrito.id),
            "statement_descriptor": "CARLOMAGNO",
        }

        # Opcional: Agregar información del cliente si está autenticado
        if carrito.usuario:
            preference_data["payer"] = {
                "name": carrito.usuario.first_name,
                "surname": carrito.usuario.last_name,
                "email": carrito.usuario.email,
            }

        preference_response = self.sdk.preference().create(preference_data)
        
        if preference_response["status"] >= 400:
            raise Exception(f"Error de Mercado Pago: {preference_response['response'].get('message', 'Error desconocido')}")
            
        return preference_response["response"]

    def procesar_pago_tarjeta(self, payment_data):
        """
        Procesa un pago con tarjeta usando los datos enviados por el Card Brick.
        """
        payment_response = self.sdk.payment().create(payment_data)
        
        if payment_response["status"] >= 400:
            response_data = payment_response.get('response') or {}
            error_detail = response_data.get('message', 'Error desconocido')
            # Intentar obtener más detalles del error si existen
            if 'cause' in response_data:
                causes = response_data['cause']
                if isinstance(causes, list) and len(causes) > 0:
                    error_detail = causes[0].get('description', error_detail)
            
            raise ValueError(f"Error de pago: {error_detail}")
            
        return payment_response["response"]
