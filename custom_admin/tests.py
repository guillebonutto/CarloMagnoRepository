import json
import re
import uuid
from io import BytesIO
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.db import connections
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from productos.forms import ProductoForm
from productos.cache_keys import PRODUCT_FORM_CHOICES_CACHE_KEY
from productos.models import (
    Calce,
    Categoria,
    Cliente,
    Color,
    CorteCalce,
    DocumentoProveedor,
    DocumentoProveedorItem,
    Estilo,
    Marca,
    MovimientoCaja,
    MovimientoCuentaCorriente,
    MovimientoProveedor,
    MovimientoVendedor,
    Pedido,
    Producto,
    ProductoStock,
    Proveedor,
    RubroCaja,
    Talle,
    Tipo,
    Venta,
    VentaItem,
    VentaPago,
    VentaPosPendienteMercadoPago,
    Vendedor,
)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class PanelPasswordTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            username='panel-admin',
            email='admin@example.com',
            password='Old-Complex-Password-739!',
            is_staff=True,
        )
        self.customer = user_model.objects.create_user(
            username='customer',
            email='customer@example.com',
            password='Old-Complex-Password-739!',
        )

    def test_staff_can_change_password_without_losing_session(self):
        self.client.force_login(self.admin)
        page = self.client.get(reverse('cambiar_contrasena'))
        self.assertEqual(page.status_code, 200)

        response = self.client.post(reverse('cambiar_contrasena'), {
            'old_password': 'Old-Complex-Password-739!',
            'new_password1': 'New-Complex-Password-739!',
            'new_password2': 'New-Complex-Password-739!',
        })

        self.assertRedirects(response, reverse('cambiar_contrasena'))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('New-Complex-Password-739!'))
        self.assertEqual(int(self.client.session['_auth_user_id']), self.admin.pk)

    def test_non_staff_cannot_use_panel_password_change(self):
        self.client.force_login(self.customer)
        response = self.client.get(reverse('cambiar_contrasena'))

        self.assertRedirects(response, reverse('inicio'))

    def test_reset_request_sends_email_only_to_staff_accounts(self):
        login_page = self.client.get(reverse('login'))
        self.assertContains(login_page, reverse('panel_password_reset'))

        response = self.client.post(reverse('panel_password_reset'), {
            'email': self.customer.email,
        })

        self.assertRedirects(response, reverse('panel_password_reset_done'))
        self.assertEqual(len(mail.outbox), 0)

        response = self.client.post(reverse('panel_password_reset'), {
            'email': self.admin.email,
        })

        self.assertRedirects(response, reverse('panel_password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/panel/recuperar-contrasena/', mail.outbox[0].body)

    def test_staff_can_complete_email_password_reset(self):
        self.client.post(reverse('panel_password_reset'), {'email': self.admin.email})
        reset_url = re.search(
            r'http://testserver(/panel/recuperar-contrasena/[^/\s]+/[^/\s]+/)',
            mail.outbox[0].body,
        ).group(1)

        response = self.client.get(reset_url)
        self.assertEqual(response.status_code, 302)
        reset_url = response.url
        response = self.client.get(reset_url)
        self.assertEqual(response.status_code, 200)
        response = self.client.post(reset_url, {
            'new_password1': 'Reset-Complex-Password-739!',
            'new_password2': 'Reset-Complex-Password-739!',
        })

        self.assertRedirects(response, reverse('panel_password_reset_complete'))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('Reset-Complex-Password-739!'))


class PanelProductEditTests(TestCase):
    def setUp(self):
        cache.delete(PRODUCT_FORM_CHOICES_CACHE_KEY)
        self.admin = get_user_model().objects.create_user(
            username='product-admin',
            password='Test-Password-739!',
            is_staff=True,
        )
        self.original_brand = Marca.objects.create(nombre='Marca anterior')
        self.updated_brand = Marca.objects.create(nombre='Marca nueva')
        self.product = Producto.objects.create(
            codigo='TEST-PANEL-001',
            nombre='Producto de prueba',
            descripcion='Descripción original',
            precio='100.00',
            marca=self.original_brand,
        )
        self.client.force_login(self.admin)

    def tearDown(self):
        cache.delete(PRODUCT_FORM_CHOICES_CACHE_KEY)
        super().tearDown()

    def test_product_list_can_filter_by_code_and_preserves_filter_when_sorting(self):
        other_product = Producto.objects.create(
            codigo='OTHER-002',
            nombre='Otro producto',
            descripcion='Otro producto de prueba',
            precio='200.00',
        )

        response = self.client.get(
            reverse('admin_productos'),
            {'codigo': 'test-panel'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.product.codigo)
        self.assertNotContains(response, other_product.codigo)
        self.assertContains(response, 'codigo=test-panel')
        self.assertContains(response, 'aria-expanded="true"')
        self.assertNotContains(
            response,
            'id="producto-detalle-{}" hidden'.format(self.product.pk),
        )

    def test_product_list_searches_code_name_or_brand_in_one_query(self):
        other_product = Producto.objects.create(
            codigo='OTHER-003',
            nombre='Otra prenda',
            descripcion='Prenda sin coincidencias',
            precio='200.00',
            marca=self.updated_brand,
        )

        for search_term in (
            self.product.codigo,
            self.product.nombre,
            self.original_brand.nombre,
        ):
            response = self.client.get(
                reverse('admin_productos'),
                {'buscar': search_term},
            )

            self.assertEqual(response.status_code, 200)
            self.assertContains(response, self.product.codigo)
            self.assertNotContains(response, other_product.codigo)
            self.assertContains(
                response,
                'placeholder="Buscar por código, nombre o marca"',
            )

    def test_product_list_expands_product_details_and_stock_variants(self):
        self.product.calce = 'SEMICHUPIN'
        self.product.save(update_fields=['calce'])
        color = Color.objects.create(nombre='Azul prueba')
        talle = Talle.objects.create(nombre='Mediano prueba', abbreviation='MP')
        ProductoStock.objects.create(
            producto=self.product,
            color=color,
            talle=talle,
            stock=3,
        )

        response = self.client.get(reverse('admin_productos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-expanded="false"')
        self.assertContains(
            response,
            'aria-label="Expandir detalle y stock de Producto de prueba"',
        )
        self.assertContains(response, 'data-product-details-content')
        self.assertNotContains(response, 'Azul prueba')

        detail_response = self.client.get(
            reverse('detalle_producto', args=[self.product.pk]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, 'Código')
        self.assertContains(detail_response, 'Descripción original')
        self.assertContains(detail_response, 'Azul prueba')
        self.assertContains(detail_response, 'Mediano prueba')
        self.assertContains(detail_response, 'Semichupín (Slim Fit)')
        self.assertContains(detail_response, 'Total por color')

    def test_product_list_paginates_and_preserves_active_filters(self):
        for index in range(26):
            Producto.objects.create(
                codigo='PAGING-{}'.format(index),
                nombre='Paginado {:02d}'.format(index),
                descripcion='Producto de paginación',
                precio='100.00',
            )

        response = self.client.get(
            reverse('admin_productos'),
            {'codigo': 'PAGING', 'page': '2'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Página 2 de 2')
        self.assertContains(response, 'PAGING-25')
        self.assertNotContains(response, 'PAGING-00')
        self.assertContains(response, '?page=1&amp;codigo=PAGING')

    def test_category_filter_shows_matching_products_expanded(self):
        category = Categoria.objects.create(nombre='Categoría de prueba')
        self.product.categoria = category
        self.product.save(update_fields=['categoria'])

        response = self.client.get(
            reverse('admin_productos'),
            {'categoria': str(category.pk)},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-expanded="true"')
        self.assertNotContains(
            response,
            'id="producto-detalle-{}" hidden'.format(self.product.pk),
        )

    def test_product_ui_distinguishes_subcategory_from_optional_attribute(self):
        pants = Categoria.objects.filter(
            nombre='Pantalones',
            parent__isnull=True,
        ).order_by('pk').first()
        if pants is None:
            pants = Categoria.objects.create(nombre='Pantalones')
        chino = Categoria.objects.create(nombre='Chino', parent=pants)
        self.product.categoria = chino
        self.product.save(update_fields=['categoria'])
        CorteCalce.objects.create(corte='Corte Chino', calce='RECTO')
        CorteCalce.objects.create(corte='Clásico', calce='PINZADO')
        CorteCalce.objects.create(corte='Slim / Entallado', calce='SEMICHUPIN')

        list_response = self.client.get(reverse('admin_productos'))
        self.assertContains(list_response, 'Pantalones &gt; Chino')

        edit_response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )
        self.assertContains(edit_response, 'Categoría / subcategoría')
        self.assertContains(edit_response, 'Corte y calce')
        self.assertContains(edit_response, 'Corte Chino / Recto (Regular / Straight)')
        self.assertContains(edit_response, 'Clásico / Pinzado (Pleated)')
        self.assertContains(edit_response, 'Slim / Entallado / Semichupín (Slim Fit)')

    def test_edit_product_shows_one_combined_cut_and_fit_field(self):
        response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )

        self.assertContains(response, 'Corte y calce')
        self.assertNotContains(response, 'Calce / fit *')
        self.assertNotContains(response, 'Corte *</label>')

    def test_new_product_form_has_quick_add_for_combination_and_brand(self):
        response = self.client.get(reverse('agregar_producto'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '>+ Marca</button>')
        self.assertContains(response, '>+ Corte y calce</button>')
        self.assertContains(response, 'id="catalog-quick-add-error"')
        self.assertContains(response, reverse('api_agregar_marca_recepcion'))
        self.assertContains(response, reverse('api_agregar_corte_calce'))

    def test_new_product_redirects_to_stock_matrix_for_selected_variants(self):
        color = Color.objects.create(nombre='Verde producto nuevo', hex_code='#008000')
        talle = Talle.objects.create(nombre='Grande nuevo', abbreviation='G')
        create_response = self.client.post(
            reverse('agregar_producto'),
            {
                'codigo': 'TEST-NEW-STOCK-001',
                'nombre': 'Producto nuevo con stock',
                'descripcion': 'Producto para cargar stock al crearlo.',
                'precio': '100.00',
                'categoria': '',
                'marca': str(self.original_brand.pk),
                'calce': 'RECTO',
                'estilo': '',
                'tipo': '',
                'talles': [str(talle.pk)],
                'colores': [str(color.pk)],
                'esta_activo': 'on',
            },
        )

        product = Producto.objects.get(codigo='TEST-NEW-STOCK-001')
        edit_url = reverse('editar_producto', args=[product.pk])
        self.assertRedirects(create_response, edit_url)

        edit_response = self.client.get(edit_url)
        stock_field = 'stock_{}_{}'.format(talle.pk, color.pk)
        self.assertContains(edit_response, 'class="stock-matrix-wrap"')
        self.assertRegex(
            edit_response.content.decode(),
            r'<input[^>]*name="{}"[^>]*value="0"'.format(stock_field),
        )

        stock_response = self.client.post(
            edit_url,
            {
                'codigo': product.codigo,
                'nombre': product.nombre,
                'descripcion': product.descripcion,
                'precio': str(product.precio),
                'categoria': '',
                'marca': str(self.original_brand.pk),
                'calce': 'RECTO',
                'estilo': '',
                'tipo': '',
                'talles': [str(talle.pk)],
                'colores': [str(color.pk)],
                stock_field: '7',
                'esta_activo': 'on',
            },
        )

        self.assertRedirects(stock_response, edit_url)
        self.assertEqual(
            ProductoStock.objects.get(
                producto=product,
                color=color,
                talle=talle,
            ).stock,
            7,
        )

    def test_catalog_manages_cut_and_fit_as_one_combination(self):
        response = self.client.get(reverse('cortes_calces'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Corte y calce')
        self.assertContains(
            response,
            'href="{}"'.format(reverse('cortes_calces')),
        )

        response = self.client.post(
            reverse('cortes_calces'),
            {'corte': 'corte catalogo 782', 'calce': 'calce catalogo 782'},
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            CorteCalce.objects.filter(
                corte='Corte catalogo 782',
                calce='Calce catalogo 782',
            ).exists(),
            list(response.context['messages']),
        )

        duplicate = self.client.post(
            reverse('cortes_calces'),
            {'corte': 'CORTE CATALOGO 782', 'calce': 'CALCE CATALOGO 782'},
            follow=True,
        )
        self.assertContains(duplicate, 'Ya existe esta combinación')

    def test_product_form_saves_combined_cut_and_fit_to_legacy_fields(self):
        combinacion = CorteCalce.objects.create(
            corte='Corte de prueba',
            calce='RECTO',
        )
        response = self.client.post(
            reverse('agregar_producto'),
            {
                'codigo': 'TEST-COMBINED-CUT-FIT',
                'nombre': 'Producto con combinación',
                'descripcion': 'Prueba de corte y calce combinados',
                'precio': '150.00',
                'corte_calce': str(combinacion.pk),
                'tipo': '',
                'talles': [],
                'colores': [],
                'esta_activo': 'on',
            },
        )

        product = Producto.objects.get(codigo='TEST-COMBINED-CUT-FIT')
        self.assertRedirects(
            response,
            reverse('editar_producto', args=[product.pk]),
        )
        self.assertEqual(product.corte_calce, combinacion)
        self.assertEqual(product.calce, 'RECTO')
        self.assertEqual(product.estilo.nombre, 'Corte de prueba')

    def test_combined_cut_fit_api_rejects_duplicate_and_empty_values(self):
        url = reverse('api_agregar_corte_calce')
        created = self.client.post(url, {'corte': 'Recto', 'calce': 'Slim'})
        self.assertEqual(created.status_code, 200)
        self.assertTrue(created.json()['success'])

        duplicate = self.client.post(url, {'corte': 'RECTO', 'calce': 'SLIM'})
        self.assertEqual(duplicate.status_code, 409)

        empty = self.client.post(url, {'corte': '', 'calce': ''})
        self.assertEqual(empty.status_code, 400)

    def test_editing_combination_updates_products_legacy_attributes(self):
        combinacion = CorteCalce.objects.create(
            corte='Corte anterior',
            calce='RECTO',
        )
        self.product.corte_calce = combinacion
        self.product.sync_corte_calce_fields()
        self.product.save(update_fields=['corte_calce', 'calce', 'estilo'])

        response = self.client.post(
            reverse('cortes_calces'),
            {
                'action': 'edit',
                'combinacion_id': str(combinacion.pk),
                'corte': 'corte actualizado',
                'calce': 'holgado',
            },
        )

        self.assertRedirects(response, reverse('cortes_calces'))
        self.product.refresh_from_db()
        self.assertEqual(self.product.corte_calce.corte, 'Corte actualizado')
        self.assertEqual(self.product.calce, 'Holgado')
        self.assertEqual(self.product.estilo.nombre, 'Corte actualizado')

    def test_edit_product_color_choices_are_named_and_clickable(self):
        Color.objects.create(nombre='Azul para elegir', hex_code='#0000FF')

        response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="color-option"')
        self.assertContains(response, 'class="color-option-name">Azul para elegir</span>')
        self.assertContains(response, 'name="colores"')

    def test_edit_page_places_stock_inputs_with_size_and_color_choices(self):
        color = Color.objects.create(nombre='Negro stock', hex_code='#000000')
        talle = Talle.objects.create(nombre='Mediano', abbreviation='M')
        ProductoStock.objects.create(
            producto=self.product,
            color=color,
            talle=talle,
            stock=4,
        )

        response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            str(color.pk),
            [str(value) for value in response.context['form']['colores'].value()],
        )
        self.assertIn(
            str(talle.pk),
            [str(value) for value in response.context['form']['talles'].value()],
        )
        stock_input = re.search(
            r'<input\b[^>]*name="stock_{}_{}"[^>]*>'.format(talle.pk, color.pk),
            response.content.decode(),
        )
        self.assertIsNotNone(stock_input)
        self.assertRegex(stock_input.group(), r'\brequired(?:\s|=|>)')
        self.assertContains(response, 'Guardar variantes y stock')
        self.assertRegex(
            response.content.decode(),
            r'<input[^>]*name="stock_{}_{}"[^>]*value="4"'.format(
                talle.pk,
                color.pk,
            ),
        )
        self.assertLess(
            response.content.index(b'class="stock-matrix-wrap"'),
            response.content.index(b'Imagen del Producto'),
        )

    def test_edit_product_rejects_missing_stock_for_any_variant(self):
        color = Color.objects.create(nombre='Negro obligatorio', hex_code='#000000')
        talle = Talle.objects.create(nombre='Mediano obligatorio', abbreviation='M')
        stock = ProductoStock.objects.create(
            producto=self.product,
            color=color,
            talle=talle,
            stock=6,
        )

        response = self.client.post(
            reverse('editar_producto', args=[self.product.pk]),
            {
                'codigo': self.product.codigo,
                'nombre': 'No guardar este cambio',
                'descripcion': self.product.descripcion,
                'precio': str(self.product.precio),
                'categoria': '',
                'marca': str(self.original_brand.pk),
                'talles': [str(talle.pk)],
                'colores': [str(color.pk)],
                'stock_{}_{}'.format(talle.pk, color.pk): '',
                'esta_activo': 'on',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Completá el stock de cada combinación')
        stock_input = re.search(
            r'<input\b[^>]*name="stock_{}_{}"[^>]*>'.format(talle.pk, color.pk),
            response.content.decode(),
        )
        self.assertIsNotNone(stock_input)
        self.assertIn('value=""', stock_input.group())
        self.product.refresh_from_db()
        stock.refresh_from_db()
        self.assertEqual(self.product.nombre, 'Producto de prueba')
        self.assertEqual(stock.stock, 6)

    @override_settings(DEBUG=True)
    def test_category_parent_labels_render_without_n_plus_one(self):
        root = Categoria.objects.create(nombre='Categoría raíz')
        Categoria.objects.create(nombre='Subcategoría uno', parent=root)
        Categoria.objects.create(nombre='Subcategoría dos', parent=root)

        with self.assertNumQueries(6):
            form = ProductoForm(instance=self.product)
            choices = [
                label for _, label in form.fields['categoria'].choices
            ]

        self.assertIn('Categoría raíz > Subcategoría uno', choices)

    @override_settings(DEBUG=True)
    def test_product_form_catalog_choices_are_cached_between_forms(self):
        cache.delete(PRODUCT_FORM_CHOICES_CACHE_KEY)
        field_names = (
            'colores',
            'talles',
            'categoria',
            'marca',
            'corte_calce',
            'tipo',
        )

        with self.assertNumQueries(6):
            first_form = ProductoForm(instance=self.product)
            for name in field_names:
                list(first_form.fields[name].choices)

        for name in ('categoria', 'marca', 'corte_calce', 'tipo'):
            self.assertEqual(list(first_form.fields[name].choices)[0][0], '')

        with self.assertNumQueries(0):
            second_form = ProductoForm(instance=self.product)
            for name in field_names:
                list(second_form.fields[name].choices)

    @override_settings(DEBUG=True)
    def test_catalog_changes_invalidate_product_form_choices(self):
        cache.set(PRODUCT_FORM_CHOICES_CACHE_KEY, {'cached': True}, timeout=30)

        with self.captureOnCommitCallbacks(execute=True):
            Color.objects.create(nombre='Nuevo color')

        self.assertIsNone(cache.get(PRODUCT_FORM_CHOICES_CACHE_KEY))

    def test_combination_changes_invalidate_product_form_choices(self):
        cache.set(PRODUCT_FORM_CHOICES_CACHE_KEY, {'cached': True}, timeout=30)

        with self.captureOnCommitCallbacks(execute=True):
            CorteCalce.objects.create(corte='Corte cache', calce='RECTO')

        self.assertIsNone(cache.get(PRODUCT_FORM_CHOICES_CACHE_KEY))

    def test_chino_category_migration_preserves_fabric_types(self):
        pants = Categoria.objects.filter(
            nombre='Pantalones',
            parent__isnull=True,
        ).order_by('pk').first()
        if pants is None:
            pants = Categoria.objects.create(nombre='Pantalones')
        gabardina = Categoria.objects.create(
            nombre='Gabardina Corte Chino',
            parent=pants,
        )
        poplin = Categoria.objects.create(nombre='Poplin Chino', parent=pants)
        poplin_product = Producto.objects.create(
            codigo='TEST-POPLIN-CHINO',
            nombre='Pantalón Poplin Chino',
            descripcion='Producto de prueba',
            precio='100.00',
            categoria=poplin,
        )
        self.product.categoria = gabardina
        self.product.save(update_fields=['categoria'])

        migration = import_module(
            'productos.migrations.0035_consolidar_categorias_pantalon_chino',
        )
        migration.consolidate_chino_categories(
            django_apps,
            SimpleNamespace(connection=connections['default']),
        )

        chino = Categoria.objects.get(nombre='Chino', parent=pants)
        self.product.refresh_from_db()
        poplin_product.refresh_from_db()
        self.assertEqual(self.product.categoria, chino)
        self.assertEqual(self.product.tipo.nombre, 'Gabardina')
        self.assertEqual(poplin_product.categoria, chino)
        self.assertEqual(poplin_product.tipo.nombre, 'Poplin')
        self.assertFalse(Categoria.objects.filter(pk=gabardina.pk).exists())
        self.assertFalse(Categoria.objects.filter(pk=poplin.pk).exists())

        migration.restore_chino_categories(
            django_apps,
            SimpleNamespace(connection=connections['default']),
        )
        self.product.refresh_from_db()
        poplin_product.refresh_from_db()
        self.assertEqual(self.product.categoria.nombre, 'Gabardina Corte Chino')
        self.assertEqual(poplin_product.categoria.nombre, 'Poplin Chino')

    def test_sastreria_migration_separates_piece_cut_and_fabric(self):
        pants = Categoria.objects.filter(
            nombre='Pantalones',
            parent__isnull=True,
        ).order_by('pk').first()
        if pants is None:
            pants = Categoria.objects.create(nombre='Pantalones')
        chino = Categoria.objects.create(nombre='Chino', parent=pants)
        old_ambos = Categoria.objects.create(nombre='Ambos')
        ambo = Categoria.objects.create(nombre='Ambo', parent=old_ambos)
        old_sacos = Categoria.objects.create(nombre='Sacos/Blazers')
        saco_sport = Categoria.objects.create(nombre='Saco Sport', parent=old_sacos)
        gabardina, _ = Tipo.objects.get_or_create(nombre='Gabardina')
        vestir, _ = Tipo.objects.get_or_create(nombre='Vestir')
        chino_product = Producto.objects.create(
            codigo='TEST-SASTRERIA-CHINO',
            nombre='Pantalón gabardina',
            descripcion='Producto de prueba',
            precio='100.00',
            categoria=chino,
            tipo=gabardina,
        )
        formal_product = Producto.objects.create(
            codigo='TEST-SASTRERIA-FORMAL',
            nombre='Pantalón de vestir',
            descripcion='Producto de prueba',
            precio='100.00',
            categoria=pants,
            tipo=vestir,
        )
        ambo_product = Producto.objects.create(
            codigo='TEST-SASTRERIA-AMBO',
            nombre='Ambo liso slim',
            descripcion='Producto de prueba',
            precio='100.00',
            categoria=ambo,
        )
        cargo_product = Producto.objects.create(
            codigo='TEST-PANTALON-CASUAL',
            nombre='Pantalón cargo',
            descripcion='Producto de prueba',
            precio='100.00',
            categoria=pants,
        )

        migration = import_module('productos.migrations.0038_sastreria_catalogue')
        migration.apply_sastreria_catalogue(
            django_apps,
            SimpleNamespace(connection=connections['default']),
        )

        sastreria = Categoria.objects.get(nombre='Sastrería', parent__isnull=True)
        formal_pants = Categoria.objects.get(nombre='Pantalones', parent=sastreria)
        ambos = Categoria.objects.get(nombre='Ambos', parent=sastreria)
        sacos = Categoria.objects.get(nombre='Sacos / Blazers', parent=sastreria)
        chino_product.refresh_from_db()
        formal_product.refresh_from_db()
        ambo_product.refresh_from_db()
        cargo_product.refresh_from_db()
        self.assertEqual(chino_product.categoria, formal_pants)
        self.assertEqual(chino_product.estilo.nombre, 'Corte Chino')
        self.assertEqual(chino_product.tipo, gabardina)
        self.assertEqual(formal_product.categoria, formal_pants)
        self.assertEqual(formal_product.estilo.nombre, 'Clásico')
        self.assertIsNone(formal_product.tipo)
        self.assertEqual(ambo_product.categoria, ambos)
        self.assertEqual(ambo_product.estilo.nombre, 'Slim / Entallado')
        self.assertEqual(cargo_product.categoria, pants)
        self.assertTrue(Categoria.objects.filter(pk=sacos.pk).exists())
        self.assertFalse(Categoria.objects.filter(pk=chino.pk).exists())
        self.assertFalse(Categoria.objects.filter(pk=ambo.pk).exists())
        self.assertFalse(Categoria.objects.filter(pk=saco_sport.pk).exists())

    def test_polera_poleron_migration_separates_categories_and_fabrics(self):
        sweaters = Categoria.objects.filter(
            nombre__in=['Sweaters', 'Sweaters / Tejidos'],
            parent__isnull=True,
        ).order_by('pk').first()
        if sweaters is None:
            sweaters = Categoria.objects.create(nombre='Sweaters')
        old_cotton = Categoria.objects.create(
            nombre='Polera Algodón',
            parent=sweaters,
        )
        old_wool = Categoria.objects.create(nombre='Polera Lana', parent=sweaters)
        cotton_product = Producto.objects.create(
            codigo='TEST-POLERA-COTTON',
            nombre='Media Polera Algodón',
            descripcion='Prenda de prueba',
            precio='100.00',
            categoria=old_cotton,
        )
        wool_poleron = Producto.objects.create(
            codigo='TEST-POLERON-WOOL',
            nombre='Polerón pura lana',
            descripcion='Prenda de prueba',
            precio='100.00',
            categoria=old_wool,
        )

        migration = import_module('productos.migrations.0039_polera_poleron_categories')
        migration.reorganize_polera_poleron(
            django_apps,
            SimpleNamespace(connection=connections['default']),
        )

        sweaters.refresh_from_db()
        cotton_product.refresh_from_db()
        wool_poleron.refresh_from_db()
        polera = Categoria.objects.get(nombre='Polera', parent=sweaters)
        buzos = Categoria.objects.get(nombre='Buzos', parent__isnull=True)
        poleron = Categoria.objects.get(nombre='Polerón', parent=buzos)
        self.assertEqual(sweaters.nombre, 'Sweaters / Tejidos')
        self.assertEqual(cotton_product.categoria, polera)
        self.assertEqual(cotton_product.tipo.nombre, 'Algodón')
        self.assertEqual(wool_poleron.categoria, poleron)
        self.assertEqual(wool_poleron.tipo.nombre, 'Lana')
        self.assertFalse(Categoria.objects.filter(pk=old_cotton.pk).exists())
        self.assertFalse(Categoria.objects.filter(pk=old_wool.pk).exists())

    def test_edit_form_preserves_barcode_and_saves_brand(self):
        response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )

        self.assertContains(response, 'name="codigo"')

        response = self.client.post(
            reverse('editar_producto', args=[self.product.pk]),
            {
                'codigo': self.product.codigo,
                'nombre': self.product.nombre,
                'descripcion': self.product.descripcion,
                'precio': str(self.product.precio),
                'categoria': '',
                'marca': str(self.updated_brand.pk),
                'talles': [],
                'esta_activo': 'on',
            },
        )

        self.assertRedirects(
            response,
            reverse('editar_producto', args=[self.product.pk]),
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.codigo, 'TEST-PANEL-001')
        self.assertEqual(self.product.marca, self.updated_brand)

    def test_product_create_and_edit_form_save_a_single_style(self):
        first_style = Estilo.objects.create(nombre='Estilo de prueba A')
        second_style = Estilo.objects.create(nombre='Estilo de prueba B')
        first_type = Tipo.objects.create(nombre='Tela de prueba A')
        second_type = Tipo.objects.create(nombre='Tela de prueba B')
        response = self.client.post(
            reverse('agregar_producto'),
            {
                'codigo': 'TEST-PANEL-STYLE-001',
                'nombre': 'Producto con estilo',
                'descripcion': 'Producto de prueba',
                'precio': '100.00',
                'categoria': '',
                'marca': str(self.original_brand.pk),
                'calce': 'RECTO',
                'estilo': str(first_style.pk),
                'tipo': str(first_type.pk),
                'talles': [],
                'colores': [],
                'esta_activo': 'on',
            },
        )

        product = Producto.objects.get(codigo='TEST-PANEL-STYLE-001')
        self.assertRedirects(
            response,
            reverse('editar_producto', args=[product.pk]),
        )
        self.assertEqual(product.estilo, first_style)
        self.assertEqual(product.tipo, first_type)
        self.assertEqual(product.calce, 'RECTO')

        response = self.client.post(
            reverse('editar_producto', args=[product.pk]),
            {
                'codigo': product.codigo,
                'nombre': product.nombre,
                'descripcion': product.descripcion,
                'precio': str(product.precio),
                'categoria': '',
                'marca': str(self.original_brand.pk),
                'calce': 'PINZADO',
                'estilo': str(second_style.pk),
                'tipo': str(second_type.pk),
                'talles': [],
                'colores': [],
                'esta_activo': 'on',
            },
        )

        self.assertRedirects(
            response,
            reverse('editar_producto', args=[product.pk]),
        )
        product.refresh_from_db()
        self.assertEqual(product.estilo, second_style)
        self.assertEqual(product.tipo, second_type)
        self.assertEqual(product.calce, 'PINZADO')

    def test_quick_product_creation_saves_calce(self):
        response = self.client.post(
            reverse('api_crear_producto_rapido'),
            {
                'codigo': 'TEST-QUICK-CALCE-001',
                'nombre': 'Pantalón de prueba',
                'precio': '100.00',
                'calce': 'CHUPIN',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.assertEqual(
            Producto.objects.get(codigo='TEST-QUICK-CALCE-001').calce,
            'CHUPIN',
        )

    def test_talles_render_as_abbreviation_badges_in_product_form(self):
        Talle.objects.create(nombre='Mediano', abbreviation='M')

        response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="size-option"')
        self.assertContains(response, '>M</span>')

    def test_edit_form_keeps_an_assigned_inactive_style_available(self):
        style = Estilo.objects.create(
            nombre='Estilo inactivo',
            esta_activo=False,
        )
        self.product.estilo = style
        self.product.save(update_fields=['estilo'])

        response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            str(response.context['form']['estilo'].value()),
            str(style.pk),
        )

    def test_styles_can_be_managed_from_the_panel(self):
        response = self.client.post(reverse('agregar_estilo'), {
            'nombre': 'Estilo de prueba nuevo',
            'order': '1',
            'esta_activo': 'on',
        })

        self.assertRedirects(response, reverse('cortes_calces'))
        self.assertTrue(Estilo.objects.filter(nombre='Estilo de prueba nuevo').exists())
        self.assertContains(
            self.client.get(reverse('estilos'), follow=True),
            'Corte y calce',
        )

    def test_fabric_types_can_be_managed_from_the_panel(self):
        response = self.client.post(reverse('agregar_tipo'), {
            'nombre': 'Tela de prueba',
            'order': '1',
            'esta_activo': 'on',
        })

        self.assertRedirects(response, reverse('tipos'))
        self.assertTrue(Tipo.objects.filter(nombre='Tela de prueba').exists())
        self.assertContains(self.client.get(reverse('tipos')), 'Tela de prueba')

    def test_product_list_search_finds_product_by_code_without_stock(self):
        product = Producto.objects.get(codigo='001067')
        response = self.client.get(
            reverse('admin_productos'),
            {'buscar': '001067'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, product.nombre)
        self.assertEqual(list(response.context['productos']), [product])
        self.assertFalse(product.stock_items.exists())

    def test_saving_product_creates_missing_color_size_stock_variants_at_zero(self):
        first_color = Color.objects.create(nombre='Rojo', hex_code='#FF0000')
        second_color = Color.objects.create(nombre='Azul', hex_code='#0000FF')
        size = Talle.objects.create(
            nombre='Mediano',
            abbreviation='M',
        )
        second_size = Talle.objects.create(
            nombre='Grande',
            abbreviation='L',
        )
        ProductoStock.objects.create(
            producto=self.product,
            color=first_color,
            talle=size,
            stock=2,
        )
        response = self.client.post(
            reverse('editar_producto', args=[self.product.pk]),
            {
                'codigo': self.product.codigo,
                'nombre': self.product.nombre,
                'descripcion': self.product.descripcion,
                'precio': str(self.product.precio),
                'categoria': '',
                'marca': str(self.original_brand.pk),
                'talles': [str(size.pk), str(second_size.pk)],
                'colores': [str(first_color.pk), str(second_color.pk)],
                'stock_{}_{}'.format(size.pk, first_color.pk): '7',
                'stock_{}_{}'.format(size.pk, second_color.pk): '3',
                'stock_{}_{}'.format(second_size.pk, first_color.pk): '4',
                'stock_{}_{}'.format(second_size.pk, second_color.pk): '5',
                'esta_activo': 'on',
            },
        )

        self.assertRedirects(
            response,
            reverse('editar_producto', args=[self.product.pk]),
        )
        variants = ProductoStock.objects.filter(producto=self.product)
        self.assertEqual(variants.count(), 4)
        self.assertSetEqual(
            set(variants.values_list('color_id', flat=True)),
            {first_color.pk, second_color.pk},
        )
        self.assertSetEqual(
            set(variants.values_list('talle_id', flat=True)),
            {size.pk, second_size.pk},
        )
        self.assertEqual(
            variants.get(color=first_color, talle=size).stock,
            7,
        )
        self.assertEqual(
            set(variants.values_list('stock', flat=True)),
            {3, 4, 5, 7},
        )

        edit_response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )
        self.assertContains(edit_response, 'name="stock_{}_{}"'.format(size.pk, second_color.pk))
        self.assertContains(edit_response, 'name="stock_{}_{}"'.format(second_size.pk, first_color.pk))

    def test_staff_can_receive_stock_from_custom_panel_and_keep_variant_selection(self):
        color = Color.objects.create(nombre='Verde', hex_code='#00FF00')
        size = Talle.objects.create(nombre='Mediano', abbreviation='M')
        self.product.esta_activo = False
        self.product.save(update_fields=['esta_activo'])
        receive_url = reverse('recibir_stock')

        page = self.client.get(receive_url)

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'Recibir stock con lector')
        self.assertContains(page, '/static/css/stock.')
        self.assertEqual(page.context['form']['codigo'].field.widget.attrs['autofocus'], True)

        response = self.client.post(receive_url, {
            'codigo': self.product.codigo,
            'color': color.pk,
            'talle': size.pk,
            'calce': 'SEMICHUPIN',
        })

        self.assertRedirects(response, receive_url)
        stock = ProductoStock.objects.get(
            producto=self.product,
            color=color,
            talle=size,
        )
        self.assertEqual(stock.stock, 1)
        self.product.refresh_from_db()
        self.assertTrue(self.product.esta_activo)
        self.assertEqual(self.product.calce, 'SEMICHUPIN')

        page = self.client.get(receive_url)
        self.assertEqual(str(page.context['form']['color'].value()), str(color.pk))
        self.assertEqual(str(page.context['form']['talle'].value()), str(size.pk))


class PosPaymentTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='pos-payment-admin',
            password='Test-Password-739!',
            is_staff=True,
        )
        self.client.force_login(self.admin)
        self.product = Producto.objects.create(
            codigo='POS-PAYMENT-001',
            nombre='Producto POS',
            descripcion='Producto para probar el cobro.',
            precio='125.00',
        )
        self.color = Color.objects.create(
            nombre='Negro POS',
            hex_code='#000000',
        )
        self.talle = Talle.objects.create(
            nombre='Mediano POS',
            abbreviation='M',
        )
        self.stock = ProductoStock.objects.create(
            producto=self.product,
            color=self.color,
            talle=self.talle,
            stock=5,
        )

    def test_pos_page_uses_cache_busted_payment_script(self):
        response = self.client.get(reverse('pos_app'))

        self.assertEqual(response.status_code, 200)
        self.assertRegex(
            response.content.decode(),
            r'pos\.[a-f0-9]+\.js\?v=20261213-qr-v1',
        )
        self.assertContains(response, 'https://sdk.mercadopago.com/js/v2')
        self.assertContains(response, 'id="pos-card-payment-brick"')
        self.assertContains(response, 'id="modal-qr-payment"')
        self.assertContains(response, 'QR Mercado Pago')

    def _payload(self, medio='EFECTIVO', recibido='0'):
        return {
            'items': [{
                'producto_id': self.product.pk,
                'color_id': self.color.pk,
                'talle_id': self.talle.pk,
                'cantidad': 1,
                'precio_unitario': '125.00',
            }],
            'tipo_comprobante': 'TICKET',
            'medio_pago': medio,
            'descuento': '0',
            'recibido': recibido,
            'estado': 'COBRADA',
        }

    def test_pos_rejects_sale_when_received_amount_is_below_total(self):
        response = self.client.post(
            reverse('pos_api_ventas'),
            data=json.dumps(self._payload(recibido='0')),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('monto recibido', response.json()['error'])
        self.assertFalse(Venta.objects.exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 5)

    def test_pos_rejects_direct_debit_and_credit_card_sales(self):
        for medio in ('DEBITO', 'CREDITO', 'QR'):
            with self.subTest(medio=medio):
                response = self.client.post(
                    reverse('pos_api_ventas'),
                    data=json.dumps(self._payload(medio=medio, recibido='125.00')),
                    content_type='application/json',
                )

                self.assertEqual(response.status_code, 400)
                self.assertIn('formulario', response.json()['error'])
        self.assertFalse(Venta.objects.exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 5)

    def test_pos_sale_records_the_selected_manual_payment_method(self):
        response = self.client.post(
            reverse('pos_api_ventas'),
            data=json.dumps(self._payload(medio='TRANSFERENCIA', recibido='125.00')),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['venta']['medio_pago'], 'TRANSFERENCIA')
        self.assertEqual(
            response.json()['venta']['medio_pago_display'],
            'Transferencia',
        )
        venta = Venta.objects.get()
        self.assertEqual(venta.medio_pago, 'TRANSFERENCIA')
        self.assertEqual(venta.pagos.get().medio_pago, 'TRANSFERENCIA')
        self.assertEqual(MovimientoCaja.objects.get().medio_pago, 'TRANSFERENCIA')

    def test_pos_split_payment_records_each_collection_and_account_charge(self):
        cliente = Cliente.objects.create(
            nombre='Cuenta',
            apellidos='Dividida',
            email='split-account@example.com',
        )
        payload = self._payload(medio='MIXTO', recibido='125.00')
        payload['cliente_external_id'] = str(cliente.external_id)
        payload['pagos'] = [
            {'medio_pago': 'EFECTIVO', 'monto': '75.00'},
            {'medio_pago': 'CTA_CTE', 'monto': '50.00'},
        ]

        response = self.client.post(
            reverse('pos_api_ventas'),
            data=json.dumps(payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        venta = Venta.objects.get()
        pagos = list(venta.pagos.order_by('medio_pago'))
        self.assertEqual(
            [(pago.medio_pago, pago.monto, pago.estado) for pago in pagos],
            [
                ('CTA_CTE', Decimal('50.00'), 'PENDIENTE'),
                ('EFECTIVO', Decimal('75.00'), 'CONFIRMADO'),
            ],
        )
        movimiento = MovimientoCaja.objects.get()
        self.assertEqual(movimiento.monto, Decimal('75.00'))
        self.assertEqual(movimiento.rubro.nombre, 'Ventas')
        cargo = MovimientoCuentaCorriente.objects.get(cliente=cliente)
        self.assertEqual(cargo.tipo, 'CARGO')
        self.assertEqual(cargo.monto, Decimal('50.00'))

    def test_pos_split_payment_rejects_amount_mismatch_without_side_effects(self):
        payload = self._payload(medio='MIXTO', recibido='125.00')
        payload['pagos'] = [
            {'medio_pago': 'EFECTIVO', 'monto': '60.00'},
            {'medio_pago': 'TRANSFERENCIA', 'monto': '60.00'},
        ]

        response = self.client.post(
            reverse('pos_api_ventas'),
            data=json.dumps(payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Venta.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 5)

    @override_settings(MERCADO_PAGO_ACCESS_TOKEN='test-access-token')
    @patch('custom_admin.pos_views.MercadoPagoService')
    def test_pos_card_brick_approved_payment_registers_sale(
        self,
        mercado_pago_service,
    ):
        mercado_pago_service.return_value.procesar_pago_tarjeta.return_value = {
            'status': 'approved',
            'status_detail': 'accredited',
            'payment_type_id': 'credit_card',
            'id': '123456789',
        }
        payload = self._payload(medio='CREDITO', recibido='125.00')
        payload['card_payment'] = {
            'token': 'mock-card-token',
            'payment_method_id': 'visa',
            'issuer_id': '123',
            'installments': 1,
            'transaction_amount': 125.0,
            'payer': {'email': 'buyer@example.com'},
        }

        response = self.client.post(
            reverse('pos_api_mp_tarjeta'),
            data=json.dumps(payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['venta']['medio_pago'], 'CREDITO')
        self.assertEqual(response.json()['recibido'], 125.0)
        payment_data = (
            mercado_pago_service.return_value.procesar_pago_tarjeta.call_args.args[0]
        )
        self.assertEqual(payment_data['transaction_amount'], 125.0)
        self.assertEqual(payment_data['token'], 'mock-card-token')
        venta = Venta.objects.get()
        self.assertEqual(venta.pagos.get().medio_pago, 'CREDITO')
        self.assertEqual(MovimientoCaja.objects.get().medio_pago, 'CREDITO')
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 4)

    @override_settings(MERCADO_PAGO_ACCESS_TOKEN='test-access-token')
    @patch('custom_admin.pos_views.MercadoPagoService')
    def test_pos_card_brick_rejected_payment_does_not_register_sale(
        self,
        mercado_pago_service,
    ):
        mercado_pago_service.return_value.procesar_pago_tarjeta.return_value = {
            'status': 'rejected',
            'status_detail': 'cc_rejected_other_reason',
            'payment_type_id': 'debit_card',
        }
        payload = self._payload(medio='DEBITO', recibido='125.00')
        payload['card_payment'] = {
            'token': 'mock-card-token',
            'payment_method_id': 'visa',
            'installments': 1,
            'transaction_amount': 125.0,
            'payer': {'email': 'buyer@example.com'},
        }

        response = self.client.post(
            reverse('pos_api_mp_tarjeta'),
            data=json.dumps(payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Venta.objects.exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 5)

    @override_settings(
        MERCADO_PAGO_ACCESS_TOKEN='test-access-token',
        MERCADO_PAGO_POS_ID='POS001',
    )
    @patch('custom_admin.pos_views.MercadoPagoService')
    def test_qr_sale_is_created_only_after_matching_payment_is_approved(
        self,
        mercado_pago_service,
    ):
        mercado_pago_service.return_value.crear_qr_pos.return_value = {
            'qr_data': 'mercado-pago-qr-payload',
            'in_store_order_id': 'mock-order-id',
        }
        mercado_pago_service.return_value.buscar_pagos_qr.return_value = {
            'results': [],
        }
        payload = self._payload(medio='QR', recibido='125.00')

        response = self.client.post(
            reverse('pos_api_mp_qr'),
            data=json.dumps(payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['qr_image'].startswith('data:image/png;base64,'))
        self.assertFalse(Venta.objects.exists())
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 5)
        external_reference = response.json()['external_reference']

        confirmation_payload = {'external_reference': external_reference}
        response = self.client.post(
            reverse('pos_api_mp_qr_confirmar'),
            data=json.dumps(confirmation_payload),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['pending'])
        self.assertFalse(Venta.objects.exists())

        mercado_pago_service.return_value.buscar_pagos_qr.return_value = {
            'results': [{
                'external_reference': external_reference,
                'transaction_amount': 125.0,
                'currency_id': 'ARS',
                'status': 'approved',
                'id': '123456789',
            }],
        }
        response = self.client.post(
            reverse('pos_api_mp_qr_confirmar'),
            data=json.dumps(confirmation_payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['paid'])
        venta = Venta.objects.get()
        self.assertEqual(venta.medio_pago, 'QR')
        self.assertEqual(venta.pagos.get().medio_pago, 'QR')
        self.assertEqual(MovimientoCaja.objects.get().medio_pago, 'QR')
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 4)
        repeat_confirmation = self.client.post(
            reverse('pos_api_mp_qr_confirmar'),
            data=json.dumps(confirmation_payload),
            content_type='application/json',
        )
        self.assertEqual(repeat_confirmation.status_code, 200)
        self.assertTrue(repeat_confirmation.json()['paid'])
        self.assertEqual(Venta.objects.count(), 1)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 4)

    def test_pos_cash_sale_returns_change_from_received_amount(self):
        response = self.client.post(
            reverse('pos_api_ventas'),
            data=json.dumps(self._payload(medio='EFECTIVO', recibido='150.00')),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['recibido'], 150.0)
        self.assertEqual(response.json()['vuelto'], 25.0)

    @override_settings(MERCADO_PAGO_ACCESS_TOKEN='test-access-token')
    @patch('custom_admin.pos_views.MercadoPagoService')
    def test_mercado_pago_checkout_registers_sale_only_after_approval(
        self,
        mercado_pago_service,
    ):
        mercado_pago_service.return_value.crear_preferencia_pos.return_value = {
            'init_point': 'https://mercadopago.example/checkout',
        }
        response = self.client.post(
            reverse('pos_api_mp_preferencia'),
            data=json.dumps(self._payload(medio='MP', recibido='125.00')),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()['init_point'],
            'https://mercadopago.example/checkout',
        )
        self.assertFalse(Venta.objects.exists())
        external_reference = response.json()['external_reference']
        self.assertTrue(
            VentaPosPendienteMercadoPago.objects.filter(
                external_reference=external_reference,
            ).exists()
        )
        preference_args = (
            mercado_pago_service.return_value.crear_preferencia_pos.call_args.args
        )
        self.assertEqual(preference_args[0], Decimal('125.00'))
        self.assertIn('Producto POS', preference_args[2])
        self.assertIn('Color: Negro POS', preference_args[2])
        self.assertIn('Talle: M', preference_args[2])
        self.assertIn(external_reference, preference_args[3])
        mercado_pago_service.return_value.obtener_pago.return_value = {
            'status': 'approved',
            'external_reference': external_reference,
            'transaction_amount': 125.0,
            'currency_id': 'ARS',
        }

        confirmation = {
            'external_reference': external_reference,
            'payment_id': '123456789',
            'status': 'approved',
        }
        self.client.session.flush()
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse('pos_api_mp_confirmar'),
            data=json.dumps(confirmation),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['paid'])
        venta = Venta.objects.get()
        self.assertEqual(venta.medio_pago, 'MP')
        self.assertEqual(venta.pagos.get().medio_pago, 'MP')
        self.assertEqual(MovimientoCaja.objects.get().medio_pago, 'MP')
        self.assertFalse(
            VentaPosPendienteMercadoPago.objects.filter(
                external_reference=external_reference,
            ).exists()
        )
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 4)

        self.client.post(
            reverse('pos_api_mp_confirmar'),
            data=json.dumps(confirmation),
            content_type='application/json',
        )
        self.assertEqual(Venta.objects.count(), 1)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 4)


class PanelReceiveStockModificationTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='receive-stock-admin',
            password='Test-Password-739!',
            is_staff=True,
        )
        self.client.force_login(self.admin)
        self.marca_vieja = Marca.objects.create(nombre='Marca vieja')
        self.marca_nueva = Marca.objects.create(nombre='Marca nueva')
        self.color_viejo = Color.objects.create(nombre='Azul', hex_code='#0000FF')
        self.color_nuevo = Color.objects.create(nombre='Rojo', hex_code='#FF0000')
        self.talle_viejo = Talle.objects.create(nombre='Chico', abbreviation='S')
        self.talle_nuevo = Talle.objects.create(nombre='Grande', abbreviation='L')
        self.producto = Producto.objects.create(
            codigo='MOD-001',
            nombre='Camisa de prueba',
            descripcion='Descripción de prueba',
            precio='100.00',
            marca=self.marca_vieja,
        )
        self.stock = ProductoStock.objects.create(
            producto=self.producto,
            color=self.color_viejo,
            talle=self.talle_viejo,
            stock=7,
        )
        self.receive_url = reverse('recibir_stock')
        self.modify_url = reverse('api_modificar_stock')
        self.matrix_url = reverse('api_actualizar_stock_recepcion')
        self.undo_url = reverse('api_deshacer_stock')

    def _payload(self, **overrides):
        payload = {
            'codigo': self.producto.codigo,
            'color': self.color_viejo.pk,
            'talle': self.talle_viejo.pk,
            'marca': self.marca_vieja.pk,
            'stock_id': self.stock.pk,
        }
        payload.update(overrides)
        return payload

    def test_receive_stock_page_exposes_modify_button_and_brand_field(self):
        page = self.client.get(self.receive_url)

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'id="btn-modify-stock"')
        self.assertContains(page, 'Guardar cambios')
        self.assertContains(page, 'id="det-name"')
        self.assertContains(page, 'id="stock-matrix-grid"')
        self.assertContains(page, 'id="btn-save-stock-matrix"')
        self.assertContains(page, "deleteButton.title = 'Eliminar este ingreso'")
        self.assertContains(page, "deleteButton.textContent = '🗑'")
        self.assertContains(page, 'name="marca"')
        self.assertContains(page, 'id="btn-quick-add-corte-calce"')
        self.assertContains(page, 'Corte y calce')
        self.assertContains(page, 'id="btn-quick-add-marca"')
        self.assertContains(page, 'data-duplicate-warning-for="quick-color-nombre"')
        self.assertContains(page, 'data-duplicate-warning-for="quick-talle-abbr"')
        self.assertContains(page, 'data-duplicate-warning-for="quick-talle-nombre"')
        self.assertContains(page, self.modify_url)

    def test_quick_add_calce_is_reusable_in_stock_form_and_product_updates(self):
        response = self.client.post(
            reverse('api_agregar_calce'),
            {'nombre': 'Bootcut'},
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'], data)
        self.assertEqual(data['value'], 'Bootcut')
        self.assertIn(
            ('Bootcut', 'Bootcut'),
            self.client.get(self.receive_url).context['form'].fields['calce'].choices,
        )
        response = self.client.post(
            self.modify_url,
            self._payload(calce='Bootcut'),
        )

        self.assertTrue(response.json()['success'], response.json())
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.calce, 'Bootcut')
        self.assertTrue(Calce.objects.filter(nombre='Bootcut').exists())
        self.assertTrue(
            CorteCalce.objects.filter(calce='Bootcut').exists(),
        )

    def test_quick_add_brand_rejects_case_insensitive_duplicate(self):
        url = reverse('api_agregar_marca_recepcion')
        response = self.client.post(url, {'nombre': 'Marca rápida'})

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'], data)
        self.assertEqual(data['nombre'], 'Marca rápida')

        response = self.client.post(url, {'nombre': 'marca rápida'})

        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.json()['success'])
        self.assertIn('Ya existe', response.json()['error'])
        self.assertEqual(Marca.objects.filter(nombre__iexact='Marca rápida').count(), 1)

    def test_quick_add_rejects_names_with_or_without_accents(self):
        response = self.client.post(
            reverse('api_agregar_tipo'),
            {'nombre': 'algodón pima'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['nombre'], 'Algodón pima')

        response = self.client.post(
            reverse('api_agregar_tipo'),
            {'nombre': 'ALGODON PIMA'},
        )

        self.assertEqual(response.status_code, 409)
        self.assertIn('Ya existe', response.json()['error'])
        self.assertEqual(Tipo.objects.filter(nombre__icontains='algodón pima').count(), 1)

        response = self.client.post(
            reverse('api_agregar_marca_recepcion'),
            {'nombre': 'Café'},
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse('api_agregar_marca_recepcion'),
            {'nombre': 'Cafe\u0301'},
        )
        self.assertEqual(response.status_code, 409)

        response = self.client.post(
            reverse('api_agregar_tipo'),
            {'nombre': 'Año'},
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse('api_agregar_tipo'),
            {'nombre': 'Ano'},
        )
        self.assertEqual(response.status_code, 200)

    def test_quick_add_catalog_fields_capitalize_and_reject_duplicates(self):
        test_cases = (
            (
                'api_agregar_color',
                {'nombre': 'azul nuevo', 'hex_code': '#0000FF'},
                'nombre',
                'Azul nuevo',
            ),
            (
                'api_agregar_calce',
                {'nombre': 'bootcut nuevo'},
                'nombre',
                'Bootcut nuevo',
            ),
            (
                'api_agregar_estilo',
                {'nombre': 'corte nuevo'},
                'nombre',
                'Corte nuevo',
            ),
            (
                'api_agregar_tipo',
                {'nombre': 'tela nueva'},
                'nombre',
                'Tela nueva',
            ),
            (
                'api_agregar_talle',
                {'abbreviation': 'xxt', 'nombre': 'extra talle'},
                'nombre_completo',
                'Extra talle',
            ),
        )

        for endpoint_name, payload, response_field, expected_name in test_cases:
            with self.subTest(endpoint=endpoint_name):
                response = self.client.post(reverse(endpoint_name), payload)

                self.assertEqual(response.status_code, 200, response.json())
                self.assertEqual(response.json()[response_field], expected_name)

                duplicate_response = self.client.post(
                    reverse(endpoint_name),
                    {
                        **payload,
                        'nombre': payload.get('nombre', '').upper(),
                        'abbreviation': payload.get('abbreviation', '').lower(),
                    },
                )

                self.assertEqual(duplicate_response.status_code, 409)
                self.assertIn('Ya existe', duplicate_response.json()['error'])

    def test_modify_updates_brand_without_creating_brand_or_changing_stock(self):
        marcas_iniciales = Marca.objects.count()
        response = self.client.post(
            self.modify_url,
            self._payload(marca=self.marca_nueva.pk),
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'], data)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.marca, self.marca_nueva)
        self.assertEqual(Marca.objects.count(), marcas_iniciales)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 7)

    def test_modify_updates_product_name(self):
        response = self.client.post(
            self.modify_url,
            self._payload(nombre='Camisa corregida'),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'], response.json())
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.nombre, 'Camisa corregida')
        self.assertEqual(response.json()['producto']['nombre'], 'Camisa corregida')

    def test_stock_matrix_sets_exact_quantity_for_each_size_of_selected_color(self):
        talles_adicionales = Talle.objects.create(
            nombre='Mediano',
            abbreviation='M',
        )
        ProductoStock.objects.create(
            producto=self.producto,
            color=self.color_nuevo,
            talle=self.talle_viejo,
            stock=4,
        )
        response = self.client.post(
            self.matrix_url,
            {
                'codigo': self.producto.codigo,
                'color_id': self.color_viejo.pk,
                'stock_por_talle': json.dumps({
                    str(self.talle_viejo.pk): 2,
                    str(talles_adicionales.pk): 9,
                }),
            },
        )

        self.assertEqual(response.status_code, 200, response.json())
        self.assertTrue(response.json()['success'], response.json())
        self.assertEqual(
            ProductoStock.objects.get(
                producto=self.producto,
                color=self.color_viejo,
                talle=self.talle_viejo,
            ).stock,
            2,
        )
        self.assertEqual(
            ProductoStock.objects.get(
                producto=self.producto,
                color=self.color_viejo,
                talle=talles_adicionales,
            ).stock,
            9,
        )
        self.assertEqual(
            ProductoStock.objects.get(
                producto=self.producto,
                color=self.color_nuevo,
                talle=self.talle_viejo,
            ).stock,
            4,
        )

    def test_stock_matrix_rejects_negative_quantities_without_changing_stock(self):
        response = self.client.post(
            self.matrix_url,
            {
                'codigo': self.producto.codigo,
                'color_id': self.color_viejo.pk,
                'stock_por_talle': json.dumps({
                    str(self.talle_viejo.pk): -1,
                }),
            },
        )

        self.assertEqual(response.status_code, 400)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 7)

    def test_undo_rejects_removing_more_units_than_are_available(self):
        response = self.client.post(
            self.undo_url,
            {
                'producto_id': self.producto.pk,
                'color_id': self.color_viejo.pk,
                'talle_id': self.talle_viejo.pk,
                'cantidad': 8,
            },
        )

        self.assertEqual(response.status_code, 409)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.stock, 7)

    def test_modify_updates_and_returns_calce(self):
        response = self.client.post(
            self.modify_url,
            self._payload(calce='HOLGADO'),
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'], data)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.calce, 'HOLGADO')
        self.assertEqual(data['producto']['calce'], 'HOLGADO')

    def test_modify_saves_the_unified_cut_and_fit_selection(self):
        combinacion = CorteCalce.objects.create(
            corte='Corte recepcion',
            calce='SEMICHUPIN',
        )
        response = self.client.post(
            self.modify_url,
            self._payload(corte_calce=str(combinacion.pk)),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'], response.json())
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.corte_calce, combinacion)
        self.assertEqual(self.producto.calce, 'SEMICHUPIN')
        self.assertEqual(self.producto.estilo.nombre, 'Corte recepcion')
        self.assertEqual(
            response.json()['producto']['corte_calce_id'],
            combinacion.pk,
        )

    def test_modify_moves_wrong_variant_to_correct_color_and_size(self):
        response = self.client.post(
            self.modify_url,
            self._payload(
                color=self.color_nuevo.pk,
                talle=self.talle_nuevo.pk,
            ),
        )

        data = response.json()
        self.assertTrue(data['success'], data)
        # Se reutiliza la misma variante: cambia color/talle, no se crea otra.
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.color_id, self.color_nuevo.pk)
        self.assertEqual(self.stock.talle_id, self.talle_nuevo.pk)
        self.assertEqual(self.stock.stock, 7)
        self.assertFalse(
            ProductoStock.objects.filter(
                producto=self.producto,
                color=self.color_viejo,
                talle=self.talle_viejo,
            ).exists()
        )
        self.assertEqual(len(data['stocks']), 1)

    def test_modify_merges_stock_when_correct_variant_already_exists(self):
        destino = ProductoStock.objects.create(
            producto=self.producto,
            color=self.color_nuevo,
            talle=self.talle_nuevo,
            stock=3,
        )

        response = self.client.post(
            self.modify_url,
            self._payload(
                color=self.color_nuevo.pk,
                talle=self.talle_nuevo.pk,
            ),
        )

        data = response.json()
        self.assertTrue(data['success'])
        self.assertFalse(ProductoStock.objects.filter(pk=self.stock.pk).exists())
        destino.refresh_from_db()
        self.assertEqual(destino.stock, 10)
        self.assertEqual(ProductoStock.objects.filter(producto=self.producto).count(), 1)

    def test_ajax_lookup_includes_brand_and_variant_id(self):
        response = self.client.get(
            self.receive_url,
            {'buscar_codigo': self.producto.codigo},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['producto']['marca_id'], self.marca_vieja.pk)
        self.assertEqual(data['stocks'][0]['id'], self.stock.pk)

    def test_receiving_stock_also_saves_selected_brand(self):
        response = self.client.post(
            self.receive_url,
            {
                'codigo': self.producto.codigo,
                'color': self.color_viejo.pk,
                'talle': self.talle_viejo.pk,
                'marca': self.marca_nueva.pk,
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        data = response.json()
        self.assertTrue(data['success'])
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.marca, self.marca_nueva)
        self.assertEqual(data['producto']['marca_id'], self.marca_nueva.pk)

    def test_receiving_stock_saves_edited_product_name(self):
        response = self.client.post(
            self.receive_url,
            {
                'codigo': self.producto.codigo,
                'nombre': 'Nombre corregido al recibir',
                'color': self.color_viejo.pk,
                'talle': self.talle_viejo.pk,
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(response.status_code, 200, response.json())
        self.assertTrue(response.json()['success'], response.json())
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.nombre, 'Nombre corregido al recibir')


@override_settings(SYNC_API_TOKEN='test-sync-token')
class CatalogSyncTests(TestCase):
    def test_catalog_snapshot_appends_calce_to_product_record(self):
        product = Producto.objects.create(
            codigo='SYNC-CALCE-001',
            nombre='Pantalón de prueba',
            descripcion='Producto de prueba',
            precio='100.00',
            calce='SEMICHUPIN',
        )

        response = self.client.get(
            reverse('api_sync_catalogo'),
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )

        self.assertEqual(response.status_code, 200)
        product_line = next(
            line for line in response.content.decode().splitlines()
            if line.startswith(f'P|{product.pk}|')
        )
        self.assertEqual(product_line.split('|')[-1], 'SEMICHUPIN')

    def test_catalog_snapshot_includes_managed_calces(self):
        calce = Calce.objects.create(nombre='Calce de prueba')

        response = self.client.get(
            reverse('api_sync_catalogo'),
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            f'A|{calce.pk}|Calce de prueba',
            response.content.decode().splitlines(),
        )

    def test_native_catalog_create_is_token_protected_and_idempotent(self):
        url = reverse('api_sync_catalogo_create')
        payload = json.dumps({'tipo': 'calce', 'nombre': 'Calce nativo'})
        unauthorized = self.client.post(url, payload, content_type='application/json')
        self.assertEqual(unauthorized.status_code, 401)

        response = self.client.post(
            url,
            payload,
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.decode().startswith('OK|'))
        self.assertEqual(Calce.objects.filter(nombre='Calce nativo').count(), 1)

        repeated = self.client.post(
            url,
            json.dumps({'tipo': 'calce', 'nombre': 'CALCE NATIVO'}),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(repeated.content.decode().endswith('|EXISTS\n'))
        self.assertEqual(Calce.objects.filter(nombre__iexact='Calce nativo').count(), 1)

    def test_native_rubro_create_uses_stable_id_and_rejects_id_conflicts(self):
        url = reverse('api_sync_catalogo_create')
        external_id = str(uuid.uuid4())
        payload = {
            'tipo': 'rubro',
            'external_id': external_id,
            'nombre': 'Servicios',
            'rubro_tipo': 'EGRESO',
        }

        created = self.client.post(
            url,
            json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )

        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.content.decode().strip(), f'OK|{external_id}|CREATED')
        self.assertTrue(RubroCaja.objects.filter(
            external_id=external_id,
            nombre='Servicios',
            tipo='EGRESO',
        ).exists())

        repeated = self.client.post(
            url,
            json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(repeated.content.decode().strip().endswith('|EXISTS'))
        self.assertEqual(RubroCaja.objects.filter(external_id=external_id).count(), 1)

        conflict = self.client.post(
            url,
            json.dumps({**payload, 'nombre': 'Otro rubro'}),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(conflict.status_code, 409)


@override_settings(SYNC_API_TOKEN='test-sync-token')
class NativePosSyncAccountTests(TestCase):
    def setUp(self):
        self.product = Producto.objects.create(
            codigo='NATIVE-CTA-001',
            nombre='Producto de cuenta corriente',
            descripcion='Producto para probar el POS nativo.',
            precio='125.00',
        )
        self.color = Color.objects.create(nombre='Negro nativo', hex_code='#000000')
        self.talle = Talle.objects.create(nombre='Mediano nativo', abbreviation='M')
        self.stock = ProductoStock.objects.create(
            producto=self.product,
            color=self.color,
            talle=self.talle,
            stock=3,
        )
        self.cliente = Cliente.objects.create(
            nombre='Cliente',
            apellidos='Nativo',
            email='native-pos-account@example.com',
        )

    def _payload(self, *, cliente_external_id):
        return {
            'ventas': [{
                'external_id': '865e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                'numero': 'NATIVE-CTA-0001',
                'tipo_comprobante': 'TICKET',
                'medio_pago': 'CTA_CTE',
                'estado': 'COBRADA',
                'cliente_external_id': cliente_external_id,
                'items': [{
                    'producto_id': self.product.pk,
                    'color_id': self.color.pk,
                    'talle_id': self.talle.pk,
                    'cantidad': 1,
                    'precio_unitario': '125.00',
                }],
            }],
        }

    def test_native_account_sale_sync_creates_customer_ledger_charge(self):
        response = self.client.post(
            reverse('api_sync_pos'),
            data=json.dumps(self._payload(
                cliente_external_id=str(self.cliente.external_id),
            )),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['errores'], [])
        movement = MovimientoCuentaCorriente.objects.get(cliente=self.cliente)
        self.assertEqual(movement.tipo, 'CARGO')
        self.assertEqual(movement.monto, Decimal('125.00'))
        self.assertEqual(movement.venta.cliente, self.cliente)

    def test_native_mixed_sale_links_each_payment_and_cash_movement_idempotently(self):
        payload = self._payload(cliente_external_id=str(self.cliente.external_id))
        payload['ventas'][0].update({
            'medio_pago': 'MIXTO',
            'pagos': [
                {
                    'external_id': 'b15e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                    'medio_pago': 'EFECTIVO',
                    'monto': '25.00',
                    'cash_movement_external_id': 'b25e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                },
                {
                    'external_id': 'b35e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                    'medio_pago': 'CTA_CTE',
                    'monto': '100.00',
                },
            ],
        })
        url = reverse('api_sync_pos')

        first = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()['errores'], [])

        sale = Venta.objects.get(external_id=payload['ventas'][0]['external_id'])
        cash_payment = VentaPago.objects.get(
            external_id='b15e2746-8f5e-46c2-9d8b-393ed44ae8c1',
        )
        account_payment = VentaPago.objects.get(
            external_id='b35e2746-8f5e-46c2-9d8b-393ed44ae8c1',
        )
        self.assertEqual(sale.medio_pago, 'MIXTO')
        self.assertEqual(cash_payment.movimiento_caja.external_id, uuid.UUID(
            'b25e2746-8f5e-46c2-9d8b-393ed44ae8c1',
        ))
        self.assertEqual(account_payment.movimiento_caja, None)
        charge = MovimientoCuentaCorriente.objects.get(venta_pago=account_payment)
        self.assertEqual(charge.venta, sale)
        self.assertEqual(charge.monto, Decimal('100.00'))

        repeated = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(VentaPago.objects.filter(venta=sale).count(), 2)

    def test_native_account_settlement_creates_linked_cash_payment_once(self):
        MovimientoCuentaCorriente.objects.create(
            cliente=self.cliente,
            tipo='CARGO',
            concepto='Saldo previo',
            monto='50.00',
        )
        payment_external_id = 'c15e2746-8f5e-46c2-9d8b-393ed44ae8c1'
        cash_external_id = 'c25e2746-8f5e-46c2-9d8b-393ed44ae8c1'
        payload = {
            'cuentas': [{
                'external_id': payment_external_id,
                'entidad_tipo': 'cliente',
                'entidad_nombre': 'Nativo, Cliente',
                'cliente_external_id': str(self.cliente.external_id),
                'tipo': 'PAGO',
                'concepto': 'Cobro de saldo',
                'monto': '20.00',
                'medio_pago': 'EFECTIVO',
                'cash_movement_external_id': cash_external_id,
                'fecha': timezone.now().isoformat(),
            }],
            'cajas': [{
                'external_id': cash_external_id,
                'tipo': 'INGRESO',
                'concepto': 'Cobro de saldo',
                'monto': '20.00',
                'medio_pago': 'EFECTIVO',
                'rubro_external_id': str(RubroCaja.objects.create(
                    nombre='Ventas',
                    tipo='INGRESO',
                ).external_id),
            }],
        }
        url = reverse('api_sync_pos')

        for _ in range(2):
            response = self.client.post(
                url,
                data=json.dumps(payload),
                content_type='application/json',
                HTTP_X_SYNC_TOKEN='test-sync-token',
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['errores'], [])

        payment = VentaPago.objects.get(external_id=payment_external_id)
        movement = MovimientoCaja.objects.get(external_id=cash_external_id)
        ledger_payment = MovimientoCuentaCorriente.objects.get(
            venta_pago=payment,
            tipo='PAGO',
        )
        self.assertEqual(payment.movimiento_caja, movement)
        self.assertEqual(ledger_payment.monto, Decimal('20.00'))
        self.assertEqual(MovimientoCaja.objects.filter(external_id=cash_external_id).count(), 1)

    def test_native_cash_sync_rejects_uncategorized_new_movements(self):
        response = self.client.post(
            reverse('api_sync_pos'),
            data=json.dumps({
                'cajas': [{
                    'external_id': 'd15e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                    'tipo': 'EGRESO',
                    'concepto': 'Gasto sin rubro',
                    'monto': '10.00',
                    'medio_pago': 'EFECTIVO',
                }],
            }),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('rubro', response.json()['errores'][0]['error'].lower())
        self.assertFalse(MovimientoCaja.objects.exists())

    def test_native_account_sale_without_customer_is_rejected(self):
        response = self.client.post(
            reverse('api_sync_pos'),
            data=json.dumps(self._payload(cliente_external_id=None)),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn('cliente', response.json()['errores'][0]['error'].lower())
        self.assertFalse(Venta.objects.exists())
        self.assertFalse(MovimientoCuentaCorriente.objects.exists())

    def test_native_account_movements_sync_idempotently_for_all_ledgers(self):
        vendedor, _ = Vendedor.objects.get_or_create(nombre='Vendedor nativo')
        proveedor, _ = Proveedor.objects.get_or_create(nombre='Proveedor nativo')
        payload = {
            'cuentas': [
                {
                    'external_id': 'a15e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                    'entidad_tipo': 'cliente',
                    'entidad_nombre': 'Nativo, Cliente',
                    'tipo': 'PAGO',
                    'concepto': 'Pago de cuenta corriente',
                    'monto': '50.00',
                    'fecha': timezone.now().isoformat(),
                },
                {
                    'external_id': 'a25e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                    'entidad_tipo': 'vendedor',
                    'entidad_nombre': vendedor.nombre,
                    'tipo': 'PAGO',
                    'concepto': 'Adelanto de vendedor',
                    'monto': '30.00',
                    'fecha': timezone.now().isoformat(),
                },
                {
                    'external_id': 'a35e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                    'entidad_tipo': 'proveedor',
                    'entidad_nombre': proveedor.nombre,
                    'tipo': 'PAGO',
                    'concepto': 'Pago a proveedor',
                    'monto': '20.00',
                    'fecha': timezone.now().isoformat(),
                },
            ],
        }
        url = reverse('api_sync_pos') + '?format=txt'

        first = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        first_text = first.content.decode()
        self.assertEqual(first.status_code, 200)
        self.assertNotIn('FAIL ', first_text)
        self.assertIn('OK a15e2746-8f5e-46c2-9d8b-393ed44ae8c1', first_text)
        self.assertIn('OK a25e2746-8f5e-46c2-9d8b-393ed44ae8c1', first_text)
        self.assertIn('OK a35e2746-8f5e-46c2-9d8b-393ed44ae8c1', first_text)
        self.assertEqual(MovimientoCuentaCorriente.objects.filter(external_id='a15e2746-8f5e-46c2-9d8b-393ed44ae8c1').count(), 1)
        self.assertEqual(
            MovimientoVendedor.objects.get(external_id='a25e2746-8f5e-46c2-9d8b-393ed44ae8c1').monto,
            Decimal('-30.00'),
        )
        self.assertEqual(MovimientoProveedor.objects.filter(external_id='a35e2746-8f5e-46c2-9d8b-393ed44ae8c1').count(), 1)

        repeated = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(MovimientoCuentaCorriente.objects.filter(cliente=self.cliente, tipo='PAGO').count(), 1)
        self.assertEqual(MovimientoVendedor.objects.filter(vendedor=vendedor).count(), 1)
        self.assertEqual(MovimientoProveedor.objects.filter(proveedor=proveedor).count(), 1)

    def test_native_product_sync_creates_product_and_initial_variant_idempotently(self):
        Marca.objects.get_or_create(nombre='Marca nativa')
        corte, _ = Estilo.objects.get_or_create(nombre='Corte nativo')
        tipo, _ = Tipo.objects.get_or_create(nombre='Tela nativa')
        color, _ = Color.objects.get_or_create(nombre='Azul nativo')
        talle = self.talle
        url = reverse('api_sync_pos') + '?format=txt'
        payload = {
            'productos': [{
                'external_id': 'a65e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                'codigo': 'NATIVE-NEW-001',
                'nombre': 'Nuevo producto nativo',
                'descripcion': 'Producto creado desde el ejecutable.',
                'precio': '245.50',
                'costo_actual': '120.25',
                'marca': 'Marca nativa',
                'calce': 'RECTO',
                'corte': corte.nombre,
                'tipo': tipo.nombre,
                'color': color.nombre,
                'talle': talle.abbreviation,
                'stock': 7,
            }],
        }

        first = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(first.status_code, 200)
        self.assertIn('OK a65e2746-8f5e-46c2-9d8b-393ed44ae8c1', first.content.decode())

        repeated = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertEqual(repeated.status_code, 200)
        self.assertIn('OK a65e2746-8f5e-46c2-9d8b-393ed44ae8c1', repeated.content.decode())
        self.assertEqual(Producto.objects.filter(codigo='NATIVE-NEW-001').count(), 1)
        native_product = Producto.objects.get(codigo='NATIVE-NEW-001')
        self.assertEqual(native_product.corte_calce.corte, corte.nombre)
        self.assertEqual(native_product.corte_calce.calce, 'RECTO')
        self.assertEqual(
            ProductoStock.objects.get(
                producto__codigo='NATIVE-NEW-001',
                color=color,
                talle=talle,
            ).stock,
            7,
        )

        sale = self.client.post(
            url,
            data=json.dumps({
                'ventas': [{
                    'external_id': 'b75e2746-8f5e-46c2-9d8b-393ed44ae8c1',
                    'numero': 'NATIVE-NEW-SALE-001',
                    'tipo_comprobante': 'TICKET',
                    'medio_pago': 'EFECTIVO',
                    'estado': 'COBRADA',
                    'items': [{
                        'producto_id': 999999,
                        'color_id': 999999,
                        'talle_id': 999999,
                        'codigo': 'NATIVE-NEW-001',
                        'color': color.nombre,
                        'talle': talle.abbreviation,
                        'cantidad': 1,
                        'precio_unitario': '245.50',
                    }],
                }],
            }),
            content_type='application/json',
            HTTP_X_SYNC_TOKEN='test-sync-token',
        )
        self.assertIn('OK b75e2746-8f5e-46c2-9d8b-393ed44ae8c1', sale.content.decode())
        self.assertEqual(
            ProductoStock.objects.get(
                producto__codigo='NATIVE-NEW-001',
                color=color,
                talle=talle,
            ).stock,
            6,
        )


class PanelDashboardMetricsTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='dashboard-admin',
            password='Test-Password-739!',
            is_staff=True,
        )
        self.client.force_login(self.admin)
        self.año_actual = timezone.now().year

    def _crear_pedido(self, total, estado='pagado', anio=None, mes=1, dia=10):
        pedido = Pedido.objects.create(
            email='cliente@example.com',
            nombre_completo='Cliente de prueba',
            direccion='Calle de prueba 123',
            total=Decimal(total),
            estado_pago=estado,
        )
        if anio is not None:
            Pedido.objects.filter(pk=pedido.pk).update(
                fecha_creacion=datetime(anio, mes, dia, tzinfo=dt_timezone.utc),
            )
        return pedido

    def test_dashboard_groups_sales_by_month_and_year_in_one_aggregation(self):
        self._crear_pedido('100.00', anio=self.año_actual, mes=3)
        self._crear_pedido('50.00', anio=self.año_actual, mes=3)
        self._crear_pedido('25.00', anio=self.año_actual - 1, mes=3)
        self._crear_pedido(
            '999.00',
            estado='pendiente',
            anio=self.año_actual,
            mes=4,
        )

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['ventas_totales'], Decimal('175.00'))
        self.assertEqual(response.context['cantidad_pedidos'], 3)

        actual = json.loads(response.context['forecast_actual_json'])
        anterior = json.loads(response.context['tendencia_año_anterior_json'])
        self.assertEqual(actual[2], 150.0)
        self.assertEqual(anterior[2], 25.0)
        self.assertEqual(actual[3], 0.0)

    def test_dashboard_low_stock_counts_products_by_combined_variant_stock(self):
        baseline = self.client.get(reverse('dashboard')).context['low_stock']
        colors = [
            Color.objects.create(nombre=f'Dashboard stock color {index}')
            for index in range(3)
        ]
        talle = Talle.objects.create(
            nombre='Dashboard stock talle',
            abbreviation='DST',
        )
        five_units_across_variants = Producto.objects.create(
            codigo='DASHBOARD-STOCK-005',
            nombre='Cinco unidades en varias variantes',
            descripcion='No debe contarse como stock bajo.',
            precio=Decimal('100.00'),
        )
        ProductoStock.objects.create(
            producto=five_units_across_variants,
            color=colors[0],
            talle=talle,
            stock=2,
        )
        ProductoStock.objects.create(
            producto=five_units_across_variants,
            color=colors[1],
            talle=talle,
            stock=3,
        )
        four_units = Producto.objects.create(
            codigo='DASHBOARD-STOCK-004',
            nombre='Cuatro unidades',
            descripcion='Debe contarse como stock bajo.',
            precio=Decimal('100.00'),
        )
        ProductoStock.objects.create(
            producto=four_units,
            color=colors[2],
            talle=talle,
            stock=4,
        )

        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['low_stock'], baseline + 1)


class ClientMenuWorkflowTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='client-menu-admin',
            password='Test-Password-739!',
            is_staff=True,
        )
        self.client.force_login(self.admin)
        self.cliente = Cliente.objects.create(
            nombre='Ana',
            apellidos='Prueba',
            email='ana-prueba@example.com',
        )

    def test_client_balance_and_payment_update_ledger(self):
        MovimientoCuentaCorriente.objects.create(
            cliente=self.cliente,
            tipo='CARGO',
            concepto='Venta a cuenta',
            monto=Decimal('100.00'),
        )
        MovimientoCuentaCorriente.objects.create(
            cliente=self.cliente,
            tipo='PAGO',
            concepto='Pago anterior',
            monto=Decimal('20.00'),
        )

        response = self.client.get(reverse('clientes_saldos'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '80,00')

        payment_external_id = 'e65e2746-8f5e-46c2-9d8b-393ed44ae8c1'
        payment_data = {
            'cliente_id': self.cliente.pk,
            'monto': '30.00',
            'concepto': 'Pago parcial',
            'external_id': payment_external_id,
            'medio_pago': 'EFECTIVO',
        }
        response = self.client.post(reverse('clientes_saldos'), payment_data)

        self.assertRedirects(response, reverse('clientes_saldos'))
        payment = MovimientoCuentaCorriente.objects.get(concepto='Pago parcial')
        self.assertEqual(payment.tipo, 'PAGO')
        self.assertEqual(payment.monto, Decimal('30.00'))
        self.assertIsNotNone(payment.venta_pago)
        self.assertEqual(MovimientoCaja.objects.get().monto, Decimal('30.00'))
        self.client.post(reverse('clientes_saldos'), payment_data)
        self.assertEqual(
            MovimientoCuentaCorriente.objects.filter(
                concepto='Pago parcial',
                tipo='PAGO',
            ).count(),
            1,
        )
        self.assertEqual(MovimientoCaja.objects.count(), 1)

    def test_client_payment_cannot_exceed_open_balance(self):
        MovimientoCuentaCorriente.objects.create(
            cliente=self.cliente,
            tipo='CARGO',
            concepto='Venta a cuenta',
            monto=Decimal('10.00'),
        )

        self.client.post(reverse('clientes_saldos'), {
            'cliente_id': self.cliente.pk,
            'monto': '10.01',
        })

        self.assertFalse(
            MovimientoCuentaCorriente.objects.filter(
                cliente=self.cliente,
                tipo='PAGO',
            ).exists()
        )

    def test_client_xlsx_import_and_export(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(['nombre', 'apellidos', 'email', 'activado'])
        sheet.append(['Lucía', 'Excel', 'lucia-excel@example.com', True])
        content = BytesIO()
        workbook.save(content)
        upload = SimpleUploadedFile(
            'clientes.xlsx',
            content.getvalue(),
            content_type=(
                'application/vnd.openxmlformats-officedocument.'
                'spreadsheetml.sheet'
            ),
        )

        response = self.client.post(
            reverse('clientes_importar'),
            {'archivo': upload},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            Cliente.objects.filter(email='lucia-excel@example.com').exists()
        )

        export = self.client.get(reverse('clientes_exportar'))

        self.assertEqual(export.status_code, 200)
        exported = load_workbook(BytesIO(export.content), read_only=True)
        self.assertEqual(
            next(exported.active.iter_rows(values_only=True))[0:3],
            ('nombre', 'apellidos', 'email'),
        )
        exported.close()


class ArticleMenuWorkflowTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='article-menu-admin',
            password='Test-Password-739!',
            is_staff=True,
        )
        self.client.force_login(self.admin)
        self.category = Categoria.objects.create(nombre='Rubro de prueba')
        self.product = Producto.objects.create(
            codigo='ARTICLE-MENU-001',
            nombre='Artículo de prueba',
            descripcion='Descripción de prueba',
            precio=Decimal('100.00'),
            categoria=self.category,
        )

    def test_price_adjustment_requires_confirmation_and_updates_only_matching_products(self):
        otro_rubro = Categoria.objects.create(nombre='Otro rubro')
        otro = Producto.objects.create(
            codigo='ARTICLE-MENU-002',
            nombre='Otro artículo',
            descripcion='No debe cambiar',
            precio=Decimal('50.00'),
            categoria=otro_rubro,
        )

        response = self.client.post(
            reverse('articulos_ajustar_precios', args=['rubro']),
            {
                'opcion_id': self.category.pk,
                'porcentaje': '10',
                'confirmar': '1',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.product.refresh_from_db()
        otro.refresh_from_db()
        self.assertEqual(self.product.precio, Decimal('110.00'))
        self.assertEqual(otro.precio, Decimal('50.00'))

    def test_critical_stock_uses_configurable_threshold(self):
        color = Color.objects.create(nombre='Color stock crítico')
        talle = Talle.objects.create(
            nombre='Talle stock crítico',
            abbreviation='TSC',
        )
        ProductoStock.objects.create(
            producto=self.product,
            color=color,
            talle=talle,
            stock=2,
        )

        response = self.client.get(
            reverse('articulos_stock_critico'),
            {'umbral': '2'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.product.codigo)
        self.assertEqual(
            response.context['productos'].get(pk=self.product.pk).stock_actual,
            2,
        )

    def test_stock_management_shows_filtered_total_units_and_variant_count(self):
        baseline = self.client.get(reverse('stock'))
        initial_units = baseline.context['total_stock_units']
        initial_variants = baseline.context['total_stock_items']
        color_one = Color.objects.create(nombre='Total unidades color uno')
        color_two = Color.objects.create(nombre='Total unidades color dos')
        talle = Talle.objects.create(
            nombre='Total unidades talle',
            abbreviation='TUT',
        )
        ProductoStock.objects.create(
            producto=self.product,
            color=color_one,
            talle=talle,
            stock=2,
        )
        ProductoStock.objects.create(
            producto=self.product,
            color=color_two,
            talle=talle,
            stock=3,
        )

        response = self.client.get(reverse('stock'))
        filtered_response = self.client.get(
            reverse('stock'),
            {'buscar': self.product.codigo},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_stock_units'], initial_units + 5)
        self.assertEqual(response.context['total_stock_items'], initial_variants + 2)
        self.assertEqual(filtered_response.context['total_stock_units'], 5)
        self.assertContains(response, 'unidades totales')

    def test_article_sales_summary_aggregates_completed_sales(self):
        sale = Venta.objects.create(
            numero='ARTICLE-SALE-001',
            tipo_comprobante='TICKET',
            estado='COBRADA',
            total=Decimal('200.00'),
        )
        VentaItem.objects.create(
            venta=sale,
            producto=self.product,
            cantidad=2,
            precio_unitario=Decimal('100.00'),
            subtotal=Decimal('200.00'),
        )

        response = self.client.get(reverse('articulos_ventas_resumen'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['resumen'][0]['unidades'], 2)
        self.assertEqual(response.context['resumen'][0]['total'], Decimal('200.00'))

    def test_article_xlsx_import_creates_catalog_item(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(['codigo', 'nombre', 'descripcion', 'precio'])
        sheet.append([
            'ARTICLE-IMPORT-001',
            'Artículo importado',
            'Descripción importada',
            125.5,
        ])
        content = BytesIO()
        workbook.save(content)
        upload = SimpleUploadedFile(
            'articulos.xlsx',
            content.getvalue(),
            content_type=(
                'application/vnd.openxmlformats-officedocument.'
                'spreadsheetml.sheet'
            ),
        )

        response = self.client.post(
            reverse('articulos_importar'),
            {'archivo': upload},
        )

        self.assertEqual(response.status_code, 200)
        producto = Producto.objects.get(codigo='ARTICLE-IMPORT-001')
        self.assertEqual(producto.precio, Decimal('125.50'))


class PurchaseMenuWorkflowTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='purchase-menu-admin',
            password='Test-Password-739!',
            is_staff=True,
        )
        self.client.force_login(self.admin)
        self.proveedor = Proveedor.objects.create(nombre='Proveedor prueba')
        self.producto = Producto.objects.create(
            codigo='PURCHASE-001',
            nombre='Producto compra',
            descripcion='Producto para compra',
            precio='200.00',
        )
        self.color = Color.objects.create(nombre='Color compra')
        self.talle = Talle.objects.create(
            nombre='Talle compra',
            abbreviation='TC',
        )

    def test_purchase_record_updates_stock_cost_and_supplier_ledger(self):
        response = self.client.post(reverse('compras_articulos'), {
            'proveedor_id': self.proveedor.pk,
            'numero': 'COMPRA-001',
            'fecha': '2026-12-18',
            'vencimiento': '2027-01-18',
            'producto_id': self.producto.pk,
            'color_id': self.color.pk,
            'talle_id': self.talle.pk,
            'cantidad': '3',
            'costo': '80.00',
        })

        self.assertRedirects(response, reverse('compras_articulos'))
        documento = DocumentoProveedor.objects.get(numero='COMPRA-001')
        self.assertEqual(documento.total, Decimal('240.00'))
        self.assertEqual(
            DocumentoProveedorItem.objects.get(documento=documento).cantidad,
            3,
        )
        stock = ProductoStock.objects.get(
            producto=self.producto,
            color=self.color,
            talle=self.talle,
        )
        self.assertEqual(stock.stock, 3)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.costo_actual, Decimal('80.00'))
        self.assertEqual(
            MovimientoProveedor.objects.get(proveedor=self.proveedor).tipo,
            'CARGO',
        )

