from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save

from .cache_keys import (
    PRODUCT_FORM_CHOICES_CACHE_KEY,
    PRODUCT_LIST_FILTERS_CACHE_KEY,
)
from .models import (
    Categoria,
    Color,
    CorteCalce,
    Estilo,
    Marca,
    Producto,
    Talle,
    Tipo,
)


def invalidate_product_list_filters(sender, using, **kwargs):
    transaction.on_commit(
        lambda: cache.delete(PRODUCT_LIST_FILTERS_CACHE_KEY),
        using=using,
    )


def invalidate_product_form_choices(sender, using, **kwargs):
    transaction.on_commit(
        lambda: cache.delete(PRODUCT_FORM_CHOICES_CACHE_KEY),
        using=using,
    )


def register():
    for model in (Categoria, Color, Marca, Producto, Talle):
        post_save.connect(
            invalidate_product_list_filters,
            sender=model,
            dispatch_uid=f'product-list-filters-save-{model._meta.label_lower}',
        )
        post_delete.connect(
            invalidate_product_list_filters,
            sender=model,
            dispatch_uid=f'product-list-filters-delete-{model._meta.label_lower}',
        )
    for model in (Categoria, Color, CorteCalce, Estilo, Marca, Talle, Tipo):
        post_save.connect(
            invalidate_product_form_choices,
            sender=model,
            dispatch_uid=f'product-form-choices-save-{model._meta.label_lower}',
        )
        post_delete.connect(
            invalidate_product_form_choices,
            sender=model,
            dispatch_uid=f'product-form-choices-delete-{model._meta.label_lower}',
        )
