import json
import re
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.db import connections
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from productos.forms import ProductoForm
from productos.cache_keys import PRODUCT_FORM_CHOICES_CACHE_KEY
from productos.models import Calce, Categoria, Color, Estilo, Marca, Pedido, Producto, ProductoStock, Talle, Tipo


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

        list_response = self.client.get(reverse('admin_productos'))
        self.assertContains(list_response, 'Pantalones &gt; Chino')

        edit_response = self.client.get(
            reverse('editar_producto', args=[self.product.pk]),
        )
        self.assertContains(edit_response, 'Categoría / subcategoría')
        self.assertContains(edit_response, 'Corte (opcional)')
        self.assertContains(edit_response, 'Recto (Regular / Straight)')
        self.assertContains(edit_response, 'Pinzado (Pleated)')
        self.assertContains(edit_response, 'Corte Chino')
        self.assertContains(edit_response, 'Slim / Entallado')

    def test_new_product_form_has_quick_add_for_calce_brand_and_cut(self):
        response = self.client.get(reverse('agregar_producto'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '>+ Marca</button>')
        self.assertContains(response, '>+ Calce</button>')
        self.assertContains(response, '>+ Corte</button>')
        self.assertContains(response, reverse('api_agregar_marca_recepcion'))
        self.assertContains(response, reverse('api_agregar_calce'))
        self.assertContains(response, reverse('api_agregar_estilo'))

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
            'estilo',
            'tipo',
        )

        with self.assertNumQueries(6):
            first_form = ProductoForm(instance=self.product)
            for name in field_names:
                list(first_form.fields[name].choices)

        for name in ('categoria', 'marca', 'estilo', 'tipo'):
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

        self.assertRedirects(response, reverse('admin_productos'))
        product = Producto.objects.get(codigo='TEST-PANEL-STYLE-001')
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

        self.assertRedirects(response, reverse('estilos'))
        self.assertTrue(Estilo.objects.filter(nombre='Estilo de prueba nuevo').exists())
        self.assertContains(
            self.client.get(reverse('estilos')),
            'Estilo de prueba nuevo',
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
        self.assertContains(page, 'Modificar')
        self.assertContains(page, 'name="marca"')
        self.assertContains(page, 'id="btn-quick-add-calce"')
        self.assertContains(page, 'id="btn-quick-add-marca"')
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
        self.assertIn(
            ('Bootcut', 'Bootcut'),
            ProductoForm(instance=self.producto).fields['calce'].choices,
        )

        response = self.client.post(
            self.modify_url,
            self._payload(calce='Bootcut'),
        )

        self.assertTrue(response.json()['success'], response.json())
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.calce, 'Bootcut')
        self.assertTrue(Calce.objects.filter(nombre='Bootcut').exists())

    def test_quick_add_brand_creates_or_reuses_brand(self):
        url = reverse('api_agregar_marca_recepcion')
        response = self.client.post(url, {'nombre': 'Marca rápida'})

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'], data)
        marca_id = data['id']

        response = self.client.post(url, {'nombre': 'marca rápida'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['id'], marca_id)
        self.assertEqual(Marca.objects.filter(nombre__iexact='Marca rápida').count(), 1)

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

