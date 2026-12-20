import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (
    Carrito,
    CarritoItem,
    Color,
    Pedido,
    Producto,
    ProductoStock,
    Talle,
)


class MercadoPagoCheckoutTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username='comprador',
            email='comprador@example.com',
            password='test-password',
        )
        self.client.force_login(self.user)
        self.producto = Producto.objects.create(
            nombre='Producto de prueba',
            descripcion='Producto para probar Mercado Pago',
            precio='1250.00',
        )
        self.color = Color.objects.create(nombre='Negro')
        self.talle = Talle.objects.create(nombre='Mediano', abbreviation='M')
        self.stock = ProductoStock.objects.create(
            producto=self.producto,
            color=self.color,
            talle=self.talle,
            stock=5,
        )
        self.carrito = Carrito.objects.create(usuario=self.user)
        CarritoItem.objects.create(
            carrito=self.carrito,
            producto=self.producto,
            color=self.color,
            talle=self.talle,
            cantidad=1,
        )

    @override_settings(
        MERCADO_PAGO_PUBLIC_KEY='',
        MERCADO_PAGO_ACCESS_TOKEN='',
    )
    def test_checkout_explains_when_marketplace_credentials_are_missing(self):
        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mercado Pago no está configurado')
        self.assertNotContains(response, 'cardPaymentBrick_container')

    @override_settings(
        MERCADO_PAGO_PUBLIC_KEY='TEST-PUBLIC-KEY',
        MERCADO_PAGO_ACCESS_TOKEN='TEST-ACCESS-TOKEN',
    )
    def test_checkout_renders_marketplace_payment_methods_when_configured(self):
        response = self.client.get(reverse('checkout'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'new MercadoPago("TEST-PUBLIC-KEY")')
        self.assertContains(response, 'cardPaymentBrick_container')

    @patch('productos.cart_views.MercadoPagoService')
    @override_settings(
        SITE_URL='',
        MERCADO_PAGO_ACCESS_TOKEN='TEST-ACCESS-TOKEN',
    )
    def test_preference_requires_a_public_https_return_url(self, service_class):
        response = self.client.post(reverse('iniciar_pago_mercadopago'))

        self.assertEqual(response.status_code, 400)
        self.assertIn('SITE_URL', response.json()['message'])
        service_class.return_value.crear_preferencia.assert_not_called()

    @patch('productos.cart_views.MercadoPagoService')
    @override_settings(
        SITE_URL='https://tienda.example.com/',
        MERCADO_PAGO_ACCESS_TOKEN='TEST-ACCESS-TOKEN',
    )
    def test_preference_uses_configured_public_return_urls(self, service_class):
        service_class.return_value.crear_preferencia.return_value = {
            'id': 'preference-123',
            'init_point': 'https://mercadopago.example/checkout',
        }

        response = self.client.post(reverse('iniciar_pago_mercadopago'))

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        args, kwargs = service_class.return_value.crear_preferencia.call_args
        self.assertEqual(
            args[2],
            'https://tienda.example.com' + reverse('pago_exitoso'),
        )
        self.assertEqual(kwargs['base_url'], 'https://tienda.example.com/')

    @patch('productos.cart_views.MercadoPagoService')
    def test_card_payment_uses_server_total_and_validates_gateway_response(
        self,
        service_class,
    ):
        service_class.return_value.procesar_pago_tarjeta.return_value = {
            'id': 987654,
            'status': 'approved',
            'external_reference': str(self.carrito.pk),
            'transaction_amount': 1250.00,
        }

        response = self.client.post(
            reverse('procesar_pago_tarjeta'),
            data=json.dumps({
                'transaction_amount': 0.01,
                'token': 'card-token',
                'installments': 1,
                'payment_method_id': 'visa',
                'payer': {'email': self.user.email},
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        payment_data = (
            service_class.return_value.procesar_pago_tarjeta.call_args.args[0]
        )
        self.assertEqual(payment_data['transaction_amount'], 1250.0)
        self.assertEqual(Pedido.objects.get().total, Decimal('1250.00'))
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 4)

    @patch('productos.cart_views.MercadoPagoService')
    def test_card_payment_is_not_submitted_when_stock_is_insufficient(
        self,
        service_class,
    ):
        self.stock.stock = 0
        self.stock.save(update_fields=['stock'])

        response = self.client.post(
            reverse('procesar_pago_tarjeta'),
            data=json.dumps({
                'token': 'card-token',
                'installments': 1,
                'payment_method_id': 'visa',
                'payer': {'email': self.user.email},
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 409)
        service_class.return_value.procesar_pago_tarjeta.assert_not_called()
        self.assertFalse(Pedido.objects.exists())

    @patch('productos.cart_views.MercadoPagoService')
    def test_return_marks_order_paid_only_for_matching_approved_payment(
        self,
        service_class,
    ):
        service_class.return_value.obtener_pago.return_value = {
            'id': 987654,
            'status': 'approved',
            'external_reference': str(self.carrito.pk),
            'transaction_amount': 1.00,
        }

        response = self.client.get(
            reverse('pago_exitoso'),
            {'payment_id': '987654'},
        )

        self.assertRedirects(response, reverse('pago_fallido'))
        self.assertFalse(Pedido.objects.exists())
        self.assertTrue(self.carrito.items.exists())

    @patch('productos.cart_views.MercadoPagoService')
    def test_verified_return_creates_order_and_is_idempotent(
        self,
        service_class,
    ):
        service_class.return_value.obtener_pago.return_value = {
            'id': 987654,
            'status': 'approved',
            'external_reference': str(self.carrito.pk),
            'transaction_amount': 1250.00,
        }

        url = reverse('pago_exitoso')
        first_response = self.client.get(url, {'payment_id': '987654'})
        second_response = self.client.get(url, {'payment_id': '987654'})

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertFalse(self.carrito.items.exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 4)
