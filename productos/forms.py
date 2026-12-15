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
from productos.models import (
    Calce,
    Categoria,
    Color,
    CorteCalce,
    Estilo,
    Marca,
    Producto,
    ProductoColor,
    Talle,
    Tipo,
)


class CorteCalceForm(forms.ModelForm):
    class Meta:
        model = CorteCalce
        fields = ['corte', 'calce']
        widgets = {
            'corte': forms.TextInput(attrs={
                'maxlength': 100,
                'class': 'form-control',
            }),
            'calce': forms.TextInput(attrs={
                'maxlength': 100,
                'class': 'form-control',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        corte = (cleaned_data.get('corte') or '').strip()
        calce = (cleaned_data.get('calce') or '').strip()
        corte = corte[:1].upper() + corte[1:]
        calce = calce[:1].upper() + calce[1:]
        if not corte and not calce:
            raise forms.ValidationError(
                'Ingresá al menos un corte o un calce para crear la combinación.',
            )
        duplicados = CorteCalce.objects.filter(
            corte__iexact=corte,
            calce__iexact=calce,
        )
        if self.instance.pk:
            duplicados = duplicados.exclude(pk=self.instance.pk)
        if duplicados.exists():
            raise forms.ValidationError(
                'Ya existe esta combinación de corte y calce.',
            )
        cleaned_data['corte'] = corte
        cleaned_data['calce'] = calce
        return cleaned_data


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
        'corte_calces': list(
            CorteCalce.objects.order_by('corte', 'calce').values_list(
                'pk', 'corte', 'calce',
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
    calce = forms.CharField(required=False, widget=forms.HiddenInput())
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
            'marcas',
            'corte_calce',
            'calce',
            'estilo',
            'tipo',
            'imagen',
            'esta_activo',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['estilo'].widget = forms.HiddenInput()
        self.fields['corte_calce'].queryset = CorteCalce.objects.order_by(
            'corte', 'calce',
        )
        self.fields['corte_calce'].label = 'Corte y calce'
        self.fields['corte_calce'].help_text = (
            'Elegí la combinación de corte y calce del producto.'
        )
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
            self.fields['corte_calce'].choices = [
                ('', self.fields['corte_calce'].empty_label),
                *[
                    (
                        pk,
                        str(CorteCalce(corte=corte, calce=calce)),
                    )
                    for pk, corte, calce in catalog_choices['corte_calces']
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
        self.variant_color_fields = []
        if self.is_bound:
            color_ids = (
                self.data.getlist('colores')
                if hasattr(self.data, 'getlist')
                else self.data.get('colores', ())
            )
        else:
            color_ids = self.initial.get('colores', ())
        if isinstance(color_ids, (str, int)):
            color_ids = [color_ids]
        valid_color_ids = []
        for color_id in color_ids:
            try:
                color_id = int(color_id)
            except (TypeError, ValueError):
                continue
            if color_id > 0:
                valid_color_ids.append(color_id)
        if valid_color_ids:
            colors = Color.objects.filter(pk__in=valid_color_ids).order_by(
                'order', 'nombre',
            )
            existing_variants = {}
            if self.instance.pk:
                existing_variants = {
                    variant.color_id: variant
                    for variant in ProductoColor.objects.filter(
                        producto=self.instance,
                        color__in=colors,
                    )
                }
            for color in colors:
                variant = existing_variants.get(color.pk)
                name_field = f'variante_nombre_{color.pk}'
                image_field = f'variante_imagen_{color.pk}'
                self.fields[name_field] = forms.CharField(
                    label=f'Nombre visible para {color.nombre}',
                    required=False,
                    max_length=100,
                    initial=variant.nombre if variant else '',
                    widget=forms.TextInput(attrs={
                        'class': 'form-control',
                        'placeholder': f'{color.nombre} fantasía · puntitos rojos',
                    }),
                )
                self.fields[image_field] = forms.ImageField(
                    label=f'Foto de {color.nombre}',
                    required=False,
                    widget=forms.ClearableFileInput(attrs={
                        'accept': 'image/*',
                        'class': 'form-control',
                    }),
                )
                self.variant_color_fields.append({
                    'id': color.pk,
                    'color': color,
                    'name_field': self[name_field],
                    'image_field': self[image_field],
                    'instance': variant,
                })

    def save(self, commit=True):
        product = super().save(commit=False)
        if 'corte_calce' in self.data:
            product.corte_calce = self.cleaned_data.get('corte_calce')
        elif 'calce' in self.data or 'estilo' in self.data:
            corte = self.cleaned_data.get('estilo')
            calce = self.cleaned_data.get('calce') or ''
            if corte or calce:
                product.corte_calce, _ = CorteCalce.objects.get_or_create(
                    corte=corte.nombre if corte else '',
                    calce=calce,
                )
            else:
                product.corte_calce = None
        product.sync_corte_calce_fields()
        if commit:
            product.save()
            self.save_m2m()
            product.sync_stock_variants(
                self.cleaned_data['colores'],
                self.cleaned_data['talles'],
            )
            for color in self.cleaned_data['colores']:
                variant, _ = ProductoColor.objects.get_or_create(
                    producto=product,
                    color=color,
                )
                variant.nombre = self.cleaned_data.get(
                    f'variante_nombre_{color.pk}',
                    variant.nombre,
                )
                uploaded_image = self.cleaned_data.get(
                    f'variante_imagen_{color.pk}',
                )
                if uploaded_image:
                    variant.imagen = uploaded_image
                variant.save()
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
    corte_calce = forms.ModelChoiceField(
        label='Corte y calce',
        queryset=CorteCalce.objects.order_by('corte', 'calce'),
        required=False,
    )
    calce = forms.ChoiceField(
        label='Calce / fit',
        choices=[('', '---------'), *Producto.CALCE_CHOICES],
        required=False,
        widget=forms.HiddenInput(),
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
        widget=forms.HiddenInput(),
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
        self.fields['corte_calce'].queryset = CorteCalce.objects.order_by(
            'corte', 'calce',
        )
        self.fields['talle'].widget.attrs['data-full-names'] = json.dumps(
            list(
                self.fields['talle'].queryset.values_list('nombre', flat=True),
            ),
            ensure_ascii=False,
        )
        if 'talle' in self.fields:
            self.fields['talle'].label_from_instance = lambda obj: obj.abbreviation or obj.nombre
