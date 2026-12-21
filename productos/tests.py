import base64
from io import BytesIO
from decimal import Decimal
import tempfile

from PIL import Image
from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command, CommandError
from django.urls import reverse

from .cache_keys import PRODUCT_LIST_FILTERS_CACHE_KEY
from .forms import ProductoForm
from .models import (
    Categoria,
    Color,
    Producto,
    ProductoColor,
    ProductoStock,
    ProductoTalleMedida,
    Talle,
)
from .vton_views import _garment_data_uri


class ProductoColorVariantTests(TestCase):
    def setUp(self):
        self.media_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_directory.cleanup)
        media_settings = override_settings(
            MEDIA_ROOT=self.media_directory.name,
            STORAGES={
                'default': {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage',
                },
                'staticfiles': {
                    'BACKEND': (
                        'whitenoise.storage.CompressedManifestStaticFilesStorage'
                    ),
                },
            },
        )
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.color = Color.objects.create(
            nombre='Blanco',
            hex_code='#FFFFFF',
        )
        self.talle = Talle.objects.create(
            nombre='Mediano',
            abbreviation='M',
        )

    def test_product_form_saves_variant_name_and_image(self):
        image_buffer = BytesIO()
        Image.new('RGB', (40, 40), color='white').save(
            image_buffer,
            format='PNG',
        )
        image = SimpleUploadedFile(
            'blanco-puntitos.png',
            image_buffer.getvalue(),
            content_type='image/png',
        )
        form = ProductoForm(
            data={
                'nombre': 'Camisa estampada',
                'descripcion': 'Camisa blanca con puntitos rojos',
                'precio': '25000',
                'colores': [str(self.color.pk)],
                'talles': [str(self.talle.pk)],
                f'variante_nombre_{self.color.pk}':
                    'Blanco fantasía · puntitos rojos',
            },
            files={f'variante_imagen_{self.color.pk}': image},
        )

        self.assertTrue(form.is_valid(), form.errors)
        producto = form.save()
        variante = ProductoColor.objects.get(
            producto=producto,
            color=self.color,
        )

        self.assertEqual(variante.nombre, 'Blanco fantasía · puntitos rojos')
        self.assertTrue(variante.imagen.name.startswith('productos/variantes/'))
        self.assertEqual(variante.imagen.width, 450)
        self.assertEqual(variante.imagen.height, 563)

    def test_product_detail_uses_variant_name_and_image(self):
        producto = Producto.objects.create(
            nombre='Camisa estampada',
            descripcion='Camisa blanca con puntitos rojos',
            precio=25000,
        )
        ProductoStock.objects.create(
            producto=producto,
            color=self.color,
            talle=self.talle,
            stock=1,
        )
        ProductoColor.objects.create(
            producto=producto,
            color=self.color,
            nombre='Blanco fantasía · puntitos rojos',
            imagen='productos/variantes/blanco-puntitos.png',
        )

        response = self.client.get(
            reverse('producto_detail', args=[producto.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Blanco fantasía · puntitos rojos')
        self.assertContains(response, 'data-image=')
        self.assertNotContains(response, 'images.unsplash.com')
        self.assertNotContains(response, '129.99')
        self.assertEqual(
            response.context['opciones_color'][0]['nombre'],
            'Blanco fantasía · puntitos rojos',
        )

    def test_product_detail_exposes_size_measurements_for_fit_comparison(self):
        producto = Producto.objects.create(
            nombre='Remera de prueba',
            descripcion='Prenda de prueba',
            precio=25000,
        )
        ProductoStock.objects.create(
            producto=producto,
            color=self.color,
            talle=self.talle,
            stock=1,
        )
        ProductoTalleMedida.objects.create(
            producto=producto,
            talle=self.talle,
            ancho_pecho_cm=Decimal('58.0'),
            largo_cm=Decimal('82.0'),
        )

        response = self.client.get(reverse('producto_detail', args=[producto.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-chest-width="58.0"')
        self.assertContains(response, 'data-length="82.0"')
        self.assertContains(response, 'sizeFitComparison')
        self.assertEqual(response.context['talles_con_medidas'][0]['talle'], self.talle)
        self.assertEqual(
            response.context['talles_con_medidas'][0]['ancho_pecho_cm'],
            Decimal('58.0'),
        )

    def test_chomba_detail_uses_fantasia_color_photo_and_only_stocked_options(self):
        producto = Producto.objects.create(
            nombre='Chomba Pique',
            descripcion='Chomba de prueba',
            precio=25000,
        )
        negro = Color.objects.create(nombre='Negro', hex_code='#000000')
        rojo = Color.objects.create(nombre='Rojo', hex_code='#FF0000')
        ProductoStock.objects.create(
            producto=producto,
            color=negro,
            talle=self.talle,
            stock=2,
        )
        ProductoStock.objects.create(
            producto=producto,
            color=rojo,
            talle=self.talle,
            stock=0,
        )
        ProductoColor.objects.create(
            producto=producto,
            color=negro,
            nombre='Negro Fantasía',
        )

        with override_settings(
            STORAGES={
                'default': {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage',
                },
                'staticfiles': {
                    'BACKEND': (
                        'django.contrib.staticfiles.storage.StaticFilesStorage'
                    ),
                },
            },
        ):
            response = self.client.get(
                reverse('producto_detail', args=[producto.pk]),
            )

        self.assertEqual(response.status_code, 200)
        opciones = response.context['opciones_color']
        self.assertEqual(len(opciones), 1)
        self.assertEqual(opciones[0]['nombre'], 'Negro Fantasía')
        self.assertEqual(opciones[0]['imagen_static'], 'images/chombas/negro.png')
        self.assertEqual(
            opciones[0]['swatch_static'],
            'images/chombas/swatches/negro.png',
        )
        self.assertEqual(opciones[0]['talles_ids'], [str(self.talle.pk)])
        self.assertContains(response, '/static/images/chombas/negro.png')

    def test_beige_fantasia_uses_the_approved_ocre_photo(self):
        producto = Producto.objects.create(
            nombre='Chomba Pique',
            descripcion='Chomba de prueba',
            precio=25000,
        )
        beige = Color.objects.create(nombre='Beige', hex_code='#EDE8D0')
        ProductoStock.objects.create(
            producto=producto,
            color=beige,
            talle=self.talle,
            stock=1,
        )
        ProductoColor.objects.create(
            producto=producto,
            color=beige,
            nombre='Beige Fantasía',
        )

        with override_settings(
            STORAGES={
                'default': {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage',
                },
                'staticfiles': {
                    'BACKEND': (
                        'django.contrib.staticfiles.storage.StaticFilesStorage'
                    ),
                },
            },
        ):
            response = self.client.get(
                reverse('producto_detail', args=[producto.pk]),
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context['opciones_color'][0]['imagen_static'],
            'images/chombas/mostaza-ocre.png',
        )

    def test_verde_fantasia_uses_the_striped_photo_and_fabric_swatch(self):
        producto = Producto.objects.create(
            nombre='Chomba Pique',
            descripcion='Chomba de prueba',
            precio=25000,
        )
        verde = Color.objects.create(nombre='Verde', hex_code='#008000')
        ProductoStock.objects.create(
            producto=producto,
            color=verde,
            talle=self.talle,
            stock=1,
        )
        ProductoColor.objects.create(
            producto=producto,
            color=verde,
            nombre='Verde Fantasía',
        )

        with override_settings(
            STORAGES={
                'default': {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage',
                },
                'staticfiles': {
                    'BACKEND': (
                        'django.contrib.staticfiles.storage.StaticFilesStorage'
                    ),
                },
            },
        ):
            response = self.client.get(
                reverse('producto_detail', args=[producto.pk]),
            )

        self.assertEqual(response.status_code, 200)
        opcion = response.context['opciones_color'][0]
        self.assertEqual(opcion['nombre'], 'Verde Fantasía')
        self.assertEqual(
            opcion['imagen_static'],
            'images/chombas/verde-blanco-listado.png',
        )
        self.assertEqual(
            opcion['swatch_static'],
            'images/chombas/swatches/verde-blanco-listado.png',
        )

    def test_virtual_try_on_uses_the_selected_chomba_color_image(self):
        producto = Producto.objects.create(
            nombre='Chomba Pique',
            descripcion='Chomba de prueba',
            precio=25000,
        )
        verde = Color.objects.create(nombre='Verde', hex_code='#008000')
        variante = ProductoColor.objects.create(
            producto=producto,
            color=verde,
            nombre='Verde Fantasía',
        )

        image_path = finders.find(
            'images/chombas/verde-blanco-listado.png',
        )
        with open(image_path, 'rb') as image_file:
            expected_image = image_file.read()

        image_data_uri = _garment_data_uri(producto, variante.color_id)

        self.assertTrue(image_data_uri.startswith('data:image/png;base64,'))
        self.assertEqual(
            base64.b64decode(image_data_uri.split(',', 1)[1]),
            expected_image,
        )

    def test_virtual_try_on_uses_stock_color_image_without_color_record(self):
        producto = Producto.objects.create(
            nombre='Chomba Pique',
            descripcion='Chomba de prueba',
            precio=25000,
        )
        negro = Color.objects.create(nombre='Negro', hex_code='#000000')
        ProductoStock.objects.create(
            producto=producto,
            color=negro,
            talle=self.talle,
            stock=1,
        )

        image_path = finders.find('images/chombas/negro.png')
        with open(image_path, 'rb') as image_file:
            expected_image = image_file.read()

        image_data_uri = _garment_data_uri(producto, negro.pk)

        self.assertTrue(image_data_uri.startswith('data:image/png;base64,'))
        self.assertEqual(
            base64.b64decode(image_data_uri.split(',', 1)[1]),
            expected_image,
        )

    def test_virtual_try_on_requires_login_and_is_available_to_signed_in_users(self):
        producto = Producto.objects.create(
            nombre='Chomba Pique',
            descripcion='Chomba de prueba',
            precio=25000,
        )
        negro = Color.objects.create(nombre='Negro', hex_code='#000000')
        ProductoStock.objects.create(
            producto=producto,
            color=negro,
            talle=self.talle,
            stock=1,
        )

        user = get_user_model().objects.create_user(
            username='try-on-customer',
            password='test-password',
        )
        with override_settings(
            STORAGES={
                'default': {
                    'BACKEND': 'django.core.files.storage.FileSystemStorage',
                },
                'staticfiles': {
                    'BACKEND': (
                        'django.contrib.staticfiles.storage.StaticFilesStorage'
                    ),
                },
            },
        ):
            response = self.client.get(
                reverse('producto_detail', args=[producto.pk]),
            )
            self.assertContains(response, 'Iniciar sesión para usar el probador')
            self.assertContains(response, 'next=')

            self.client.force_login(user)
            response = self.client.get(
                reverse('producto_detail', args=[producto.pk]),
            )

            self.assertContains(response, 'id="vtonImage"')
            self.assertContains(response, 'id="vtonChoosePhoto"')
            self.assertContains(response, 'id="vtonOpenCamera"')
            self.assertContains(response, 'id="vtonDropZone"')
            self.assertContains(response, 'capture="user"')
            self.assertContains(response, 'id="vtonGenerate"')
            self.assertContains(response, 'Wavespeed AI')
            self.assertContains(response, 'color_id: selColor')


class ClienteLoginRedirectTests(TestCase):
    def test_login_does_not_redirect_to_an_external_next_url(self):
        user = get_user_model().objects.create_user(
            username='safe-redirect-customer',
            password='test-password',
        )

        response = self.client.post(
            f"{reverse('login_cliente')}?next=https%3A%2F%2Fevil.example",
            {
                'username': user.username,
                'password': 'test-password',
            },
        )

        self.assertRedirects(response, reverse('inicio'))


class ReemplazoCatalogoFixtureSafetyTests(TestCase):
    def test_requires_confirmation_before_changing_catalog(self):
        producto = Producto.objects.create(
            nombre='Producto de prueba',
            descripcion='Producto de prueba',
            precio=100,
        )

        with self.assertRaises(CommandError):
            call_command(
                'replace_catalog_from_fixture',
                'unused-fixture.json',
            )

        self.assertTrue(Producto.objects.filter(pk=producto.pk).exists())

    def test_refuses_sqlite_even_with_confirmation(self):
        producto = Producto.objects.create(
            nombre='Producto de prueba',
            descripcion='Producto de prueba',
            precio=100,
        )

        with self.assertRaises(CommandError):
            call_command(
                'replace_catalog_from_fixture',
                'unused-fixture.json',
                confirm=True,
            )

        self.assertTrue(Producto.objects.filter(pk=producto.pk).exists())


class IngresoStockPorLectorTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            username='stock-admin',
            email='stock-admin@example.com',
            password='test-password',
        )
        self.client.force_login(self.user)
        self.producto = Producto.objects.create(
            codigo='001234',
            nombre='Producto de prueba',
            descripcion='Producto de prueba',
            precio=100,
            esta_activo=False,
        )
        self.color = Color.objects.create(nombre='Negro', hex_code='#000000')
        self.talle = Talle.objects.create(nombre='Mediano', abbreviation='M')
        self.url = reverse('admin:productos_productostock_recepcion')

    def test_scans_increment_selected_variant_and_activate_product(self):
        payload = {
            'codigo': self.producto.codigo,
            'color': self.color.pk,
            'talle': self.talle.pk,
        }

        response = self.client.post(self.url, payload)
        self.assertRedirects(response, self.url)
        response = self.client.post(self.url, payload)
        self.assertRedirects(response, self.url)

        stock = ProductoStock.objects.get(
            producto=self.producto,
            color=self.color,
            talle=self.talle,
        )
        self.assertEqual(stock.stock, 2)
        self.producto.refresh_from_db()
        self.assertTrue(self.producto.esta_activo)
        self.assertTrue(
            ProductoStock.objects.filter(
                producto=self.producto,
                color=self.color,
                talle=self.talle,
            ).exists()
        )

    def test_unknown_code_does_not_change_stock(self):
        response = self.client.post(self.url, {
            'codigo': '999999',
            'color': self.color.pk,
            'talle': self.talle.pk,
        })

        self.assertRedirects(response, self.url)
        self.assertFalse(ProductoStock.objects.exists())

    def test_category_parent_count_includes_nested_products(self):
        parent = Categoria.objects.create(nombre='Pantalones')
        child = Categoria.objects.create(nombre='Jeans', parent=parent)
        grandchild = Categoria.objects.create(nombre='Jean Lona', parent=child)
        self.producto.categoria = grandchild
        self.producto.save()

        response = self.client.get(reverse('categorias'))

        self.assertEqual(response.status_code, 200)
        categories = {category.pk: category for category in response.context['categories']}
        self.assertIn(parent.pk, categories)
        self.assertNotIn(child.pk, categories)
        self.assertNotIn(grandchild.pk, categories)
        self.assertEqual(categories[parent.pk].productos_totales, 1)
        self.assertNotContains(response, 'Jean Lona')
        self.assertContains(response, reverse('detalle_categoria', args=[parent.pk]))

        detail_response = self.client.get(
            reverse('detalle_categoria', args=[parent.pk])
        )
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, 'Pantalones / Jeans / Jean Lona')
        self.assertContains(detail_response, self.producto.nombre)
        self.assertContains(detail_response, 'category-detail-header')
        self.assertContains(detail_response, 'category-product-card')
        self.assertNotContains(detail_response, '>Variantes<')
        self.assertEqual(len(detail_response.context['product_groups']), 1)
        self.assertEqual(
            detail_response.context['product_groups'][0]['productos'],
            [self.producto],
        )

    def test_unused_inicio_category_is_removed(self):
        response = self.client.get(reverse('categorias'))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Categoria.objects.filter(nombre='Inicio').exists())
        self.assertNotIn(
            'Inicio',
            [category.nombre for category in response.context['categories']],
        )

    def test_admin_product_filter_includes_nested_subcategories(self):
        parent = Categoria.objects.create(nombre='Pantalones')
        child = Categoria.objects.create(nombre='Jeans', parent=parent)
        grandchild = Categoria.objects.create(nombre='Jean Lona', parent=child)
        self.producto.categoria = grandchild
        self.producto.save()

        response = self.client.get(reverse('admin_productos'), {'categoria': parent.pk})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.producto.nombre)

    def test_stock_groups_variants_by_product_initial_in_alphabetical_order(self):
        beta = Producto.objects.create(
            codigo='001235',
            nombre='Beta camisa',
            descripcion='Prueba',
            precio=100,
        )
        alfa = Producto.objects.create(
            codigo='001236',
            nombre='Árbol camisa',
            descripcion='Prueba',
            precio=100,
        )
        ProductoStock.objects.create(
            producto=beta,
            color=self.color,
            talle=self.talle,
            stock=2,
        )
        ProductoStock.objects.create(
            producto=alfa,
            color=self.color,
            talle=self.talle,
            stock=7,
        )

        response = self.client.get(reverse('stock'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [group['letter'] for group in response.context['letter_groups']],
            ['A', 'B'],
        )
        self.assertEqual(
            [item.producto.nombre for item in response.context['letter_groups'][0]['items']],
            ['Árbol camisa'],
        )
        self.assertContains(response, 'stock-letter-A')
        self.assertContains(response, 'stock-letter-B')
        self.assertContains(
            response,
            reverse('recibir_stock'),
        )

    def test_stock_search_matches_code_color_and_talle_and_accepts_sort(self):
        beta = Producto.objects.create(
            codigo='001237',
            nombre='Beta camisa',
            descripcion='Prueba',
            precio=100,
        )
        buzo = Producto.objects.create(
            codigo='001238',
            nombre='Buzo camisa',
            descripcion='Prueba',
            precio=100,
        )
        ProductoStock.objects.create(
            producto=self.producto,
            color=self.color,
            talle=self.talle,
            stock=2,
        )
        ProductoStock.objects.create(
            producto=beta,
            color=self.color,
            talle=self.talle,
            stock=7,
        )
        ProductoStock.objects.create(
            producto=buzo,
            color=self.color,
            talle=self.talle,
            stock=12,
        )

        response = self.client.get(reverse('stock'), {'orden': 'stock_desc'})
        beta_group = next(
            group for group in response.context['letter_groups']
            if group['letter'] == 'B'
        )
        self.assertEqual(
            [item.producto.nombre for item in beta_group['items']],
            ['Buzo camisa', 'Beta camisa'],
        )

        response = self.client.get(reverse('stock'), {
            'buscar': '001237',
            'orden': 'stock_desc',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_stock_items'], 1)
        self.assertEqual(response.context['sort_by'], 'stock_desc')
        self.assertEqual(response.context['search_query'], '001237')
        self.assertEqual(
            response.context['letter_groups'][0]['items'][0].producto,
            beta,
        )

        response = self.client.get(reverse('stock'), {'buscar': 'Negro'})
        self.assertEqual(response.context['total_stock_items'], 3)

        response = self.client.get(reverse('stock'), {'buscar': 'Mediano'})
        self.assertEqual(response.context['total_stock_items'], 3)

    def test_stock_edit_page_sets_quantity_and_scans_matching_article_code(self):
        stock = ProductoStock.objects.create(
            producto=self.producto,
            color=self.color,
            talle=self.talle,
            stock=0,
        )
        edit_url = reverse('editar_stock', args=[stock.pk])

        page = self.client.get(edit_url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, self.producto.nombre)
        self.assertContains(page, 'Guardar stock')
        self.assertContains(page, 'La lectora procesa cada lectura válida')
        self.assertContains(page, 'data-stock-barcode')
        self.assertContains(page, 'requestSubmit()')
        self.assertEqual(page.content.count(b'<form'), 1)
        self.assertEqual(len(page.context['quantity_form'].fields), 1)
        self.assertNotContains(page, 'presioná Enter')
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.esta_activo)

        response = self.client.post(edit_url, {
            'action': 'guardar',
            'stock': 9,
        })
        self.assertRedirects(response, edit_url)
        stock.refresh_from_db()
        self.assertEqual(stock.stock, 9)
        self.producto.refresh_from_db()
        self.assertTrue(self.producto.esta_activo)

        response = self.client.post(edit_url, {
            'action': 'escanear',
            'codigo': self.producto.codigo,
        })
        self.assertRedirects(response, edit_url)
        stock.refresh_from_db()
        self.assertEqual(stock.stock, 10)

        response = self.client.post(edit_url, {
            'action': 'escanear',
            'codigo': '999999',
        }, follow=True)
        stock.refresh_from_db()
        self.assertEqual(stock.stock, 10)
        self.assertContains(response, 'No se modificó el stock')

        response = self.client.post(edit_url, {
            'action': 'guardar',
            'stock': 0,
        })
        self.assertRedirects(response, edit_url)
        stock.refresh_from_db()
        self.assertEqual(stock.stock, 0)
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.esta_activo)

    def test_product_stays_active_until_all_variants_are_out_of_stock(self):
        second_size = Talle.objects.create(
            nombre='Grande',
            abbreviation='L',
        )
        first_variant = ProductoStock.objects.create(
            producto=self.producto,
            color=self.color,
            talle=self.talle,
            stock=1,
        )
        second_variant = ProductoStock.objects.create(
            producto=self.producto,
            color=self.color,
            talle=second_size,
            stock=2,
        )

        first_variant.stock = 0
        first_variant.save(update_fields=['stock'])
        self.producto.refresh_from_db()
        self.assertTrue(self.producto.esta_activo)

        second_variant.stock = 0
        second_variant.save(update_fields=['stock'])
        self.producto.refresh_from_db()
        self.assertFalse(self.producto.esta_activo)

    def test_stock_list_edit_action_opens_custom_panel_editor(self):
        stock = ProductoStock.objects.create(
            producto=self.producto,
            color=self.color,
            talle=self.talle,
            stock=1,
        )

        response = self.client.get(reverse('stock'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            reverse('editar_stock', args=[stock.pk]),
        )
        self.assertNotContains(
            response,
            f'/admin/productos/productostock/{stock.pk}/change/',
        )


class ProductListFacetTests(TestCase):
    def test_price_range_and_available_variants_include_only_active_stock(self):
        cache.delete(PRODUCT_LIST_FILTERS_CACHE_KEY)
        black = Color.objects.create(nombre='Negro')
        white = Color.objects.create(nombre='Blanco')
        unavailable = Color.objects.create(nombre='Azul')
        medium = Talle.objects.create(nombre='Mediano', abbreviation='M')
        large = Talle.objects.create(nombre='Grande', abbreviation='L')
        small = Talle.objects.create(nombre='Chico', abbreviation='S')

        affordable = Producto.objects.create(
            nombre='Producto económico',
            descripcion='Prueba',
            precio=100,
        )
        premium = Producto.objects.create(
            nombre='Producto premium',
            descripcion='Prueba',
            precio=300,
        )
        out_of_stock = Producto.objects.create(
            nombre='Producto sin stock',
            descripcion='Prueba',
            precio=50,
            esta_activo=False,
        )
        ProductoStock.objects.create(
            producto=affordable,
            color=black,
            talle=medium,
            stock=2,
        )
        ProductoStock.objects.create(
            producto=premium,
            color=white,
            talle=large,
            stock=1,
        )
        ProductoStock.objects.create(
            producto=out_of_stock,
            color=unavailable,
            talle=small,
            stock=0,
        )

        response = self.client.get(reverse('productos'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['precio_min_db'], 100)
        self.assertEqual(response.context['precio_max_db'], 300)
        self.assertCountEqual(
            response.context['colores_con_stock'],
            [black.pk, white.pk],
        )
        self.assertCountEqual(
            response.context['talles_con_stock'],
            [medium.pk, large.pk],
        )

    def test_category_filter_includes_nested_subcategories(self):
        cache.delete(PRODUCT_LIST_FILTERS_CACHE_KEY)
        parent = Categoria.objects.create(nombre='Pantalones')
        child = Categoria.objects.create(nombre='Chino', parent=parent)
        grandchild = Categoria.objects.create(nombre='Slim', parent=child)
        producto = Producto.objects.create(
            nombre='Chino slim',
            descripcion='Prueba',
            precio=100,
            categoria=grandchild,
        )

        response = self.client.get(
            reverse('productos'),
            {'categoria': parent.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, producto.nombre)


class ProductListImageLoadingTests(TestCase):
    def test_only_initial_product_images_load_eagerly(self):
        cache.delete(PRODUCT_LIST_FILTERS_CACHE_KEY)
        for index in range(5):
            Producto.objects.create(
                nombre=f'Producto {index}',
                descripcion='Prueba',
                precio=100,
                imagen=f'productos/test-{index}.jpg',
            )

        response = self.client.get(reverse('productos'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content.count(b'loading="eager"'), 4)
        self.assertEqual(response.content.count(b'loading="lazy"'), 1)
        self.assertEqual(response.content.count(b'fetchpriority="high"'), 1)


@override_settings(DEBUG=True)
class ProductListFilterCacheTests(TestCase):
    def setUp(self):
        cache.delete(PRODUCT_LIST_FILTERS_CACHE_KEY)

    def tearDown(self):
        cache.delete(PRODUCT_LIST_FILTERS_CACHE_KEY)

    def test_filter_option_cache_is_invalidated_after_catalog_save(self):
        url = reverse('productos')
        first_response = self.client.get(url)
        self.assertEqual(first_response.status_code, 200)

        with self.captureOnCommitCallbacks(execute=True):
            new_color = Color.objects.create(nombre='Nuevo color')

        refreshed_response = self.client.get(url)

        self.assertEqual(refreshed_response.status_code, 200)
        self.assertIn(new_color, refreshed_response.context['colores'])
