import json

from django import forms
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils.html import format_html
from productos.cache_keys import (
    PRODUCT_FORM_CHOICES_CACHE_KEY,
    PRODUCT_FORM_CHOICES_CACHE_TIMEOUT,
)
from productos.models import Calce, Categoria, Color, Estilo, Marca, Producto, Talle, Tipo


def _product_form_choices():
    choices = cache.get(PRODUCT_FORM_CHOICES_CACHE_KEY) if settings.DEBUG else None
    if choices is not None:
        return choices

    choices = {
        'categorias': [
            (
                pk,
                '{} > {}'.format(parent_name, name) if parent_name else name,
            )
            for pk, name, parent_name in Categoria.objects.order_by(
                'nombre',
            ).values_list('pk', 'nombre', 'parent__nombre')
        ],
        'colores': [
            (
                pk,
                format_html(
                    '<span class="color-swatch" style="background-color: {};" aria-hidden="true"></span>'
                    '<span class="color-option-name">{}</span>',
                    hex_code or '#000000',
                    name,
                ),
            )
            for pk, hex_code, name in Color.objects.order_by(
                'order', 'nombre',
            ).values_list('pk', 'hex_code', 'nombre')
        ],
        'marcas': list(
            Marca.objects.order_by('nombre').values_list('pk', 'nombre'),
        ),
        'talles': list(
            Talle.objects.order_by('order', 'nombre').values_list(
                'pk', 'abbreviation',
            ),
        ),
        'estilos': list(
            Estilo.objects.order_by('order', 'nombre').values_list(
                'pk', 'nombre', 'esta_activo',
            ),
        ),
        'tipos': list(
            Tipo.objects.order_by('order', 'nombre').values_list(
                'pk', 'nombre', 'esta_activo',
            ),
        ),
    }

    if settings.DEBUG:
        cache.set(
            PRODUCT_FORM_CHOICES_CACHE_KEY,
            choices,
            timeout=PRODUCT_FORM_CHOICES_CACHE_TIMEOUT,
        )
    return choices


class ProductoForm(forms.ModelForm):
    colores = forms.ModelMultipleChoiceField(
        queryset=Color.objects.all(),
        widget=forms.CheckboxSelectMultiple(),
        label="Colores disponibles",
        required=False
    )
    talles = forms.ModelMultipleChoiceField(
        queryset=Talle.objects.all(),
        widget=forms.CheckboxSelectMultiple(),
        label="Talles disponibles",
        required=False,
    )

    class Meta:
        model = Producto
        fields = [
            'codigo',
            'nombre',
            'descripcion',
            'precio',
            'categoria',
            'marca',
            'calce',
            'estilo',
            'tipo',
            'imagen',
            'esta_activo',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        calce_choices = list(Producto.CALCE_CHOICES)
        known_calces = {value for value, _ in calce_choices}
        calce_choices.extend(
            (nombre, nombre)
            for nombre in Calce.objects.order_by('nombre').values_list(
                'nombre', flat=True,
            )
            if nombre not in known_calces
        )
        self.fields['calce'].choices = [('', '---------'), *calce_choices]
        self.fields['colores'].label_from_instance = lambda obj: format_html(
            '<span class="color-swatch" style="background-color: {};" aria-hidden="true"></span>'
            '<span class="color-option-name">{}</span>',
            obj.hex_code or '#000000',
            obj.nombre,
        )
        self.fields['colores'].queryset = Color.objects.order_by('order', 'nombre')
        self.fields['talles'].queryset = Talle.objects.order_by('order', 'nombre')
        self.fields['categoria'].queryset = Categoria.objects.select_related(
            'parent',
        ).order_by('nombre')
        self.fields['categoria'].label = 'Categoría / subcategoría'
        self.fields['categoria'].help_text = (
            'Elegí la prenda, por ejemplo: Sastrería > Pantalones, '
            'Sweaters / Tejidos > Polera o Buzos > Polerón.'
        )
        self.fields['calce'].help_text = (
            'Recto: cae derecho. Semichupín: ajustado sin apretar. '
            'Chupín: bien ajustado. Holgado: más amplio. '
            'Pinzado: uno o dos pliegues delanteros.'
        )
        self.fields['estilo'].label = 'Corte (opcional)'
        self.fields['estilo'].help_text = (
            'Moldería del producto: Clásico, Corte Chino o Slim / Entallado.'
        )
        estilo_filter = Q(esta_activo=True)
        if self.instance.estilo_id:
            estilo_filter |= Q(pk=self.instance.estilo_id)
        self.fields['estilo'].queryset = Estilo.objects.filter(
            estilo_filter,
        ).order_by('order', 'nombre')
        tipo_filter = Q(esta_activo=True)
        if self.instance.tipo_id:
            tipo_filter |= Q(pk=self.instance.tipo_id)
        self.fields['tipo'].queryset = Tipo.objects.filter(
            tipo_filter,
        ).order_by('order', 'nombre')
        if not self.is_bound:
            catalog_choices = _product_form_choices()
            self.fields['colores'].choices = catalog_choices['colores']
            self.fields['talles'].choices = catalog_choices['talles']
            self.fields['categoria'].choices = [
                ('', self.fields['categoria'].empty_label),
                *catalog_choices['categorias'],
            ]
            self.fields['marca'].choices = [
                ('', self.fields['marca'].empty_label),
                *catalog_choices['marcas'],
            ]
            self.fields['estilo'].choices = [
                ('', self.fields['estilo'].empty_label),
                *[
                    (pk, nombre)
                    for pk, nombre, esta_activo in catalog_choices['estilos']
                    if esta_activo or pk == self.instance.estilo_id
                ],
            ]
            self.fields['tipo'].choices = [
                ('', self.fields['tipo'].empty_label),
                *[
                    (pk, nombre)
                    for pk, nombre, esta_activo in catalog_choices['tipos']
                    if esta_activo or pk == self.instance.tipo_id
                ],
            ]
        self.fields['talles'].label_from_instance = lambda obj: obj.abbreviation

    def save(self, commit=True):
        product = super().save(commit=commit)
        if commit:
            product.sync_stock_variants(
                self.cleaned_data['colores'],
                self.cleaned_data['talles'],
            )
        return product


class IngresoStockPorLectorForm(forms.Form):
    codigo = forms.CharField(
        label='Código del artículo',
        max_length=50,
        strip=True,
        widget=forms.TextInput(attrs={
            'autofocus': True,
            'autocomplete': 'off',
            'placeholder': 'Escaneá el código del artículo',
        }),
    )
    cantidad = forms.IntegerField(
        label='Cantidad a sumar',
        min_value=1,
        initial=1,
        required=False,
        widget=forms.NumberInput(attrs={
            'min': '1',
            'value': '1',
            'class': 'form-control',
            'style': 'max-width: 130px;',
        }),
    )
    color = forms.ModelChoiceField(
        label='Color',
        queryset=Color.objects.filter(esta_activo=True).order_by('order', 'nombre'),
    )
    talle = forms.ModelChoiceField(
        label='Talle',
        queryset=Talle.objects.filter(esta_activo=True).order_by('order', 'nombre'),
    )
    calce = forms.ChoiceField(
        label='Calce / fit',
        choices=[('', '---------'), *Producto.CALCE_CHOICES],
        required=False,
    )
    marca = forms.ModelChoiceField(
        label='Marca',
        queryset=Marca.objects.all().order_by('nombre'),
        required=False,
    )
    estilo = forms.ModelChoiceField(
        label='Corte (opcional)',
        queryset=Estilo.objects.filter(esta_activo=True).order_by('order', 'nombre'),
        required=False,
    )
    tipo = forms.ModelChoiceField(
        label='Tipo de tela',
        queryset=Tipo.objects.filter(esta_activo=True).order_by('order', 'nombre'),
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        calce_choices = list(Producto.CALCE_CHOICES)
        known_calces = {value for value, _ in calce_choices}
        calce_choices.extend(
            (nombre, nombre)
            for nombre in Calce.objects.order_by('nombre').values_list(
                'nombre', flat=True,
            )
            if nombre not in known_calces
        )
        self.fields['calce'].choices = [('', '---------'), *calce_choices]
        self.fields['talle'].widget.attrs['data-full-names'] = json.dumps(
            list(
                self.fields['talle'].queryset.values_list('nombre', flat=True),
            ),
            ensure_ascii=False,
        )
        if 'talle' in self.fields:
            self.fields['talle'].label_from_instance = lambda obj: obj.abbreviation or obj.nombre
