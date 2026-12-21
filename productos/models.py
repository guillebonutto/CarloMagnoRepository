from django.db import models, transaction
from django.core.validators import MinValueValidator
from PIL import Image, ImageOps
from django_countries.fields import CountryField
from io import BytesIO
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.contrib.auth.models import User
from django.utils import timezone
import uuid
import sys

class Categoria(models.Model):
    nombre = models.CharField(max_length=100, verbose_name='Nombre')
    descripcion = models.TextField(blank=True, verbose_name='Descripción')
    parent = models.ForeignKey(
        'self', 
        on_delete=models.CASCADE, 
        null=True, 
        blank=True, 
        related_name='subcategorias', 
        verbose_name='Categoría Padre'
    )

    class Meta:
        verbose_name = 'Categoría'
        verbose_name_plural = 'Categorías'
        ordering = ['nombre']

    def __str__(self):
        if self.parent:
            return f"{self.parent.nombre} > {self.nombre}"
        return self.nombre


class Color(models.Model):
    nombre = models.CharField(max_length=50, unique=True, verbose_name='Nombre')
    hex_code = models.CharField(
        max_length=7, 
        verbose_name='Código Hexadecimal',
        help_text='Formato: #RRGGBB (ejemplo: #FF0000 para rojo)',
        default='#000000'
    )
    order = models.PositiveIntegerField(default=0, verbose_name='Orden de visualización')
    esta_activo = models.BooleanField(default=True, verbose_name='Está activo')

    class Meta:
        verbose_name = 'Color'
        verbose_name_plural = 'Colores'
        ordering = ['order', 'nombre']

    def __str__(self):
        return self.nombre


class Talle(models.Model):
    nombre = models.CharField(max_length=20, unique=True, verbose_name='Talle')
    abbreviation = models.CharField(
        max_length=10, 
        verbose_name='Abreviatura',
        help_text='Ej: XS, S, M, L, XL'
    )
    order = models.PositiveIntegerField(default=0, verbose_name='Orden de visualización')
    esta_activo = models.BooleanField(default=True, verbose_name='Está activo')

    class Meta:
        verbose_name = 'Talle'
        verbose_name_plural = 'Talles'
        ordering = ['order', 'nombre']

    def __str__(self):
        return f"{self.abbreviation} - {self.nombre}"


class Estilo(models.Model):
    nombre = models.CharField(max_length=100, unique=True, verbose_name='Nombre')
    order = models.PositiveIntegerField(default=0, verbose_name='Orden de visualización')
    esta_activo = models.BooleanField(default=True, verbose_name='Está activo')

    class Meta:
        verbose_name = 'Corte'
        verbose_name_plural = 'Cortes'
        ordering = ['order', 'nombre']

    def __str__(self):
        return self.nombre


class Tipo(models.Model):
    nombre = models.CharField(max_length=100, unique=True, verbose_name='Nombre')
    order = models.PositiveIntegerField(default=0, verbose_name='Orden de visualización')
    esta_activo = models.BooleanField(default=True, verbose_name='Está activo')

    class Meta:
        verbose_name = 'Tipo de tela'
        verbose_name_plural = 'Tipos de tela'
        ordering = ['order', 'nombre']

    def __str__(self):
        return self.nombre


class Calce(models.Model):
    nombre = models.CharField(max_length=100, unique=True, verbose_name='Nombre')

    class Meta:
        verbose_name = 'Calce'
        verbose_name_plural = 'Calces'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class CorteCalce(models.Model):
    corte = models.CharField(max_length=100, blank=True, default='', verbose_name='Corte')
    calce = models.CharField(max_length=100, blank=True, default='', verbose_name='Calce')

    class Meta:
        verbose_name = 'Corte y calce'
        verbose_name_plural = 'Cortes y calces'
        ordering = ['corte', 'calce']
        constraints = [
            models.UniqueConstraint(
                fields=['corte', 'calce'],
                name='unique_corte_calce_pair',
            ),
        ]

    def __str__(self):
        calce_label = dict(Producto.CALCE_CHOICES).get(self.calce, self.calce)
        return ' / '.join(value for value in (self.corte, calce_label) if value) or 'Sin corte ni calce'


class Marca(models.Model):
    nombre = models.CharField(max_length=100, unique=True, verbose_name='Nombre')
    logo = models.ImageField(
        upload_to='marcas/',
        null=True,
        blank=True,
        verbose_name='Logo'
    )
    website = models.URLField(blank=True, verbose_name='Sitio web')
    descripcion = models.TextField(blank=True, verbose_name='Descripción')

    class Meta:
        verbose_name = 'Marca'
        verbose_name_plural = 'Marcas'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    CALCE_CHOICES = (
        ('RECTO', 'Recto (Regular / Straight)'),
        ('SEMICHUPIN', 'Semichupín (Slim Fit)'),
        ('CHUPIN', 'Chupín (Skinny)'),
        ('HOLGADO', 'Holgado (Relaxed / Loose)'),
        ('PINZADO', 'Pinzado (Pleated)'),
    )

    codigo = models.CharField(
        max_length=50,
        unique=True,
        null=True,
        blank=True,
        verbose_name='Código de artículo'
    )
    nombre = models.CharField(max_length=200, verbose_name='Nombre')
    descripcion = models.TextField(verbose_name='Descripción')
    precio = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        validators=[MinValueValidator(0)],
        verbose_name='Precio'
    )
    costo_actual = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name='Costo Actual'
    )
    categoria = models.ForeignKey(
        Categoria, 
        on_delete=models.SET_NULL, 
        null=True,
        blank=True,
        related_name='productos',
        verbose_name='Categoría'
    )
    calce = models.CharField(
        max_length=100,
        choices=CALCE_CHOICES,
        blank=True,
        default='',
        verbose_name='Calce / fit',
    )
    estilo = models.ForeignKey(
        Estilo,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='productos',
        verbose_name='Corte',
    )
    corte_calce = models.ForeignKey(
        CorteCalce,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='productos',
        verbose_name='Corte y calce',
    )
    tipo = models.ForeignKey(
        Tipo,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='productos',
        verbose_name='Tipo de tela',
    )
    marca = models.ForeignKey(
        Marca,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='productos',
        verbose_name='Marca'
    )
    marcas = models.ManyToManyField(
        Marca,
        blank=True,
        related_name='productos_multi',
        verbose_name='Marcas asociadas'
    )
    imagen = models.ImageField(
        upload_to='productos/', 
        null=True, 
        blank=True,
        verbose_name='Imagen principal'
    )
    esta_activo = models.BooleanField(default=True, verbose_name='Está activo')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de creación')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Última actualización')

    class Meta:
        verbose_name = 'Producto'
        verbose_name_plural = 'Productos'
        ordering = ['-created_at']

    def __str__(self):
        return self.nombre

    def sync_corte_calce_fields(self):
        combo = self.corte_calce
        self.calce = combo.calce if combo else ''
        if combo and combo.corte:
            self.estilo = Estilo.objects.filter(
                nombre__iexact=combo.corte,
            ).first()
            if self.estilo is None:
                self.estilo = Estilo.objects.create(nombre=combo.corte)
        else:
            self.estilo = None

    def sync_stock_variants(self, colores, talles):
        if not self.pk:
            return

        database = self._state.db or 'default'
        existentes = set(
            ProductoStock.objects.using(database)
            .filter(producto_id=self.pk)
            .values_list('color_id', 'talle_id')
        )
        nuevos = [
            ProductoStock(
                producto_id=self.pk,
                color_id=color.pk,
                talle_id=talle.pk,
                stock=0,
            )
            for color in colores
            for talle in talles
            if (color.pk, talle.pk) not in existentes
        ]
        if nuevos:
            with transaction.atomic(using=database):
                ProductoStock.objects.using(database).bulk_create(nuevos, ignore_conflicts=True)
            self.sync_active_status_with_stock()

    def sync_active_status_with_stock(self):
        database = self._state.db or 'default'
        has_stock = self.stock_items.using(database).filter(stock__gt=0).exists()
        if self.esta_activo != has_stock:
            self.esta_activo = has_stock
            self.save(
                using=database,
                update_fields=['esta_activo', 'updated_at'],
            )
    
    def save(self, *args, **kwargs):
        """Redimensionar imagen y auto-categorizar si es necesario"""
        # _committed=False significa que es un archivo nuevo recién subido (no el que ya está en disco)
        if self.imagen and not getattr(self.imagen, '_committed', True):
            self.imagen = self.resize_image(self.imagen)
        
        # Auto-categorizar "Ambos" si no tiene categoría
        if not self.categoria and 'ambo' in self.nombre.lower():
            try:
                self.categoria = Categoria.objects.get(nombre='Ambos')
            except:
                pass

        super().save(*args, **kwargs)
    
    @staticmethod
    def resize_image(image_field):
        """Redimensiona la imagen a 450x563px manteniendo proporción con fondo blanco"""
        try:
            # Abrir la imagen y corregir orientación EXIF (evita que se rote 90º)
            img = Image.open(image_field)
            img = ImageOps.exif_transpose(img)
            
            # Convertir a RGB si es necesario (para PNG con transparencia)
            if img.mode in ('RGBA', 'LA', 'P'):
                # Crear fondo blanco
                background = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'P':
                    img = img.convert('RGBA')
                background.paste(img, mask=img.split()[-1] if img.mode == 'RGBA' else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            
            # Calcular las nuevas dimensiones manteniendo proporción
            img.thumbnail((450, 563), Image.Resampling.LANCZOS)
            
            # Crear canvas de 450x563 con fondo blanco
            canvas = Image.new('RGB', (450, 563), (255, 255, 255))
            
            # Centrar la imagen en el canvas
            offset_x = (450 - img.width) // 2
            offset_y = (563 - img.height) // 2
            canvas.paste(img, (offset_x, offset_y))
            
            # Guardar en memoria
            output = BytesIO()
            canvas.save(output, format='PNG', quality=95, optimize=True)
            output.seek(0)
            
            # Crear nuevo archivo
            original_name = image_field.name.split('/')[-1]
            base_name = original_name.rsplit('.', 1)[0]
            new_name = f"{base_name}_450x563.png"
            
            return InMemoryUploadedFile(
                output,
                'imagen',
                new_name,
                'image/png',
                output.getbuffer().nbytes,
                None
            )
        except Exception as e:
            print(f"Error al redimensionar imagen: {e}")
            return image_field
    
    def get_colores_disponibles(self):
        """Retorna los colores disponibles para este producto"""
        return Color.objects.filter(productostock__producto=self).distinct()
    
    def get_talles_disponibles(self):
        """Retorna los talles disponibles para este producto"""
        return Talle.objects.filter(
            productostock__producto=self
        ).distinct()


class ProductoStock(models.Model):
    producto = models.ForeignKey(
        Producto,
        on_delete=models.CASCADE,
        related_name='stock_items',
        verbose_name='Producto'
    )
    color = models.ForeignKey(
        Color,
        on_delete=models.PROTECT,
        related_name='productostock',
        verbose_name='Color'
    )
    talle = models.ForeignKey(
        Talle,
        on_delete=models.PROTECT,
        related_name='productostock',
        verbose_name='Talle'
    )
    stock = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
        verbose_name='Stock disponible'
    )

    class Meta:
        verbose_name = 'Stock de producto'
        verbose_name_plural = 'Stock de productos'
        unique_together = ['producto', 'color', 'talle']
        ordering = ['producto', 'color__order', 'talle__order']

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        database = self._state.db or 'default'
        producto = Producto.objects.using(database).get(pk=self.producto_id)
        producto.sync_active_status_with_stock()

    def __str__(self):
        return f"{self.producto.nombre} - {self.color.nombre} - {self.talle.abbreviation}: {self.stock} unidades"


class ProductoColor(models.Model):
    producto = models.ForeignKey(
        Producto,
        on_delete=models.CASCADE,
        related_name='variantes_color',
        verbose_name='Producto',
    )
    color = models.ForeignKey(
        Color,
        on_delete=models.PROTECT,
        related_name='variantes_producto',
        verbose_name='Color',
    )
    nombre = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Nombre visible',
        help_text='Ejemplo: Blanco fantasía · puntitos rojos',
    )
    imagen = models.ImageField(
        upload_to='productos/variantes/',
        null=True,
        blank=True,
        verbose_name='Imagen de esta variante',
    )

    class Meta:
        verbose_name = 'Variante de color de producto'
        verbose_name_plural = 'Variantes de color de productos'
        ordering = ['producto', 'color__order', 'color__nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['producto', 'color'],
                name='unique_producto_color_variant',
            ),
        ]

    def save(self, *args, **kwargs):
        if self.imagen and not getattr(self.imagen, '_committed', True):
            self.imagen = Producto.resize_image(self.imagen)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre or f'{self.producto.nombre} - {self.color.nombre}'


class ProductoTalleMedida(models.Model):
    producto = models.ForeignKey(
        Producto,
        on_delete=models.CASCADE,
        related_name='medidas_talle',
        verbose_name='Producto',
    )
    talle = models.ForeignKey(
        Talle,
        on_delete=models.PROTECT,
        related_name='medidas_producto',
        verbose_name='Talle',
    )
    ancho_pecho_cm = models.DecimalField(
        max_digits=5,
        decimal_places=1,
        null=True,
        blank=True,
        verbose_name='Ancho de pecho (cm)',
        help_text='Medir la prenda extendida, de axila a axila.',
    )
    largo_cm = models.DecimalField(
        max_digits=5,
        decimal_places=1,
        null=True,
        blank=True,
        verbose_name='Largo (cm)',
        help_text='Desde el punto alto del hombro hasta el ruedo.',
    )

    class Meta:
        verbose_name = 'Medida por talle'
        verbose_name_plural = 'Medidas por talle'
        ordering = ['talle__order', 'talle__nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['producto', 'talle'],
                name='unique_producto_talle_medida',
            ),
        ]

    def __str__(self):
        return f'{self.producto.nombre} - {self.talle.abbreviation}'


class GrupoCliente(models.Model):
    nombre = models.CharField(max_length=100, verbose_name='Nombre del Grupo')
    descuento = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        verbose_name='Descuento (%)',
        help_text='Porcentaje de descuento para este grupo'
    )

    class Meta:
        verbose_name = 'Grupo de Cliente'
        verbose_name_plural = 'Grupos de Clientes'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class Cliente(models.Model):
    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    TRATAMIENTO_CHOICES = [
        ('SR', 'Sr.'),
        ('SRA', 'Sra.'),
        ('SRTA', 'Srta.'),
        ('DR', 'Dr.'),
        ('DRA', 'Dra.'),
    ]

    tratamiento = models.CharField(
        max_length=10,
        choices=TRATAMIENTO_CHOICES,
        default='SR',
        verbose_name='Tratamiento'
    )
    nombre = models.CharField(max_length=100, verbose_name='Nombre')
    apellidos = models.CharField(max_length=100, verbose_name='Apellidos')
    email = models.EmailField(unique=True, verbose_name='Correo Electrónico')
    grupo = models.ForeignKey(
        GrupoCliente,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clientes',
        verbose_name='Grupo'
    )
    ventas_totales = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        verbose_name='Ventas Totales'
    )
    activado = models.BooleanField(default=True, verbose_name='Cuenta Activada')
    boletin = models.BooleanField(default=False, verbose_name='Suscrito a Boletín')
    ofertas_asociados = models.BooleanField(default=False, verbose_name='Ofertas de Asociados')
    fecha_registro = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de Registro')
    ultima_visita = models.DateTimeField(null=True, blank=True, verbose_name='Última Visit')

    class Meta:
        verbose_name = 'Cliente'
        verbose_name_plural = 'Clientes'
        ordering = ['-fecha_registro']

    def __str__(self):
        return f"{self.get_tratamiento_display()} {self.nombre} {self.apellidos}"


class Direccion(models.Model):
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.CASCADE,
        related_name='direcciones',
        verbose_name='Cliente'
    )
    nombre = models.CharField(max_length=100, verbose_name='Nombre')
    apellidos = models.CharField(max_length=100, verbose_name='Apellidos')
    direccion = models.CharField(max_length=200, verbose_name='Dirección')
    codigo_postal = models.CharField(max_length=20, verbose_name='Código Postal/Zip')
    ciudad = models.CharField(max_length=100, verbose_name='Ciudad')
    pais = CountryField(blank_label='(Seleccionar país)', verbose_name='País')
    telefono = models.CharField(max_length=20, blank=True, verbose_name='Teléfono')
    es_predeterminada = models.BooleanField(default=False, verbose_name='Dirección Predeterminada')

    class Meta:
        verbose_name = 'Dirección'
        verbose_name_plural = 'Direcciones'
        ordering = ['-es_predeterminada', 'cliente']

    def __str__(self):
        return f"{self.nombre} {self.apellidos} - {self.ciudad}, {self.pais}"
    
class Carrito(models.Model):
    usuario = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        verbose_name='Usuario'
    )
    session_key = models.CharField(
        max_length=40,
        null=True,
        blank=True,
        verbose_name='ID de Sesión'
    )
    creado = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de Creación')
    actualizado = models.DateTimeField(auto_now=True, verbose_name='Última Actualización')

    class Meta:
        verbose_name = 'Carrito'
        verbose_name_plural = 'Carritos'
        ordering = ['-actualizado']

    def __str__(self):
        return f"Carrito {self.id} - {self.usuario or self.session_key}"

    def get_total(self):
        """Calcula el total del carrito"""
        return sum(item.get_subtotal() for item in self.items.all())

    def get_cantidad_total(self):
        """Obtiene la cantidad total de productos"""
        return sum(item.cantidad for item in self.items.all())


class CarritoItem(models.Model):
    carrito = models.ForeignKey(
        Carrito,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='Carrito'
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.CASCADE,
        verbose_name='Producto'
    )
    color = models.ForeignKey(
        Color,
        on_delete=models.CASCADE,
        verbose_name='Color'
    )
    talle = models.ForeignKey(
        Talle,
        on_delete=models.CASCADE,
        verbose_name='Talle'
    )
    cantidad = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name='Cantidad'
    )
    agregado = models.DateTimeField(auto_now_add=True, verbose_name='Agregado')

    class Meta:
        verbose_name = 'Item del Carrito'
        verbose_name_plural = 'Items del Carrito'
        unique_together = ['carrito', 'producto', 'color', 'talle']

    def __str__(self):
        return f"{self.producto.nombre} - {self.color.nombre} - {self.talle.abbreviation} x{self.cantidad}"

    def get_subtotal(self):
        """Calcula el subtotal del item"""
        return self.producto.precio * self.cantidad

    def get_stock_disponible(self):
        """Obtiene el stock disponible para esta combinación"""
        try:
            stock = ProductoStock.objects.get(
                producto=self.producto,
                color=self.color,
                talle=self.talle
            )
            return stock.stock
        except ProductoStock.DoesNotExist:
            return 0

# ========== MODELOS DE VENTAS Y PROMOCIONES (NUEVO) ==========

class Cupon(models.Model):
    codigo = models.CharField(max_length=50, unique=True, verbose_name='Código de Cupón')
    descuento_porcentaje = models.PositiveIntegerField(default=0, verbose_name='Descuento (%)')
    activo = models.BooleanField(default=True, verbose_name='Activo')
    fecha_inicio = models.DateField(null=True, blank=True)
    fecha_fin = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = 'Cupón de Descuento'
        verbose_name_plural = 'Cupones de Descuento'

    def __str__(self):
        return f"{self.codigo} (-{self.descuento_porcentaje}%)"

class Pedido(models.Model):
    ESTADOS_PAGO = [
        ('pendiente', 'Pendiente'),
        ('pagado', 'Pagado'),
        ('fallido', 'Fallido'),
    ]
    ESTADOS_ENTREGA = [
        ('PENDIENTE', 'Pendiente'),
        ('PREPARACION', 'En preparación'),
        ('ENVIADO', 'Enviado'),
        ('ENTREGADO', 'Entregado'),
    ]

    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Cliente')
    email = models.EmailField(verbose_name='Email de Contacto')
    nombre_completo = models.CharField(max_length=255, verbose_name='Nombre Completo')
    direccion = models.TextField(verbose_name='Dirección de Envío')
    total = models.DecimalField(max_digits=12, decimal_places=2, verbose_name='Total')
    cupon = models.ForeignKey(Cupon, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Cupón Usado')
    estado_pago = models.CharField(max_length=20, choices=ESTADOS_PAGO, default='pendiente')
    estado_entrega = models.CharField(
        max_length=20,
        choices=ESTADOS_ENTREGA,
        default='PENDIENTE',
        db_index=True,
    )
    mercadopago_id = models.CharField(max_length=100, blank=True, null=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de Compra')

    class Meta:
        verbose_name = 'Pedido'
        verbose_name_plural = 'Pedidos'
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f"Pedido #{self.id} - {self.nombre_completo}"

    def get_estacion(self):
        """Calcula la estación del año (Hemisferio Sur)"""
        m = self.fecha_creacion.month
        d = self.fecha_creacion.day
        if (m == 12 and d >= 21) or m in [1, 2] or (m == 3 and d < 21):
            return "Verano"
        elif (m == 3 and d >= 21) or m in [4, 5] or (m == 6 and d < 21):
            return "Otoño"
        elif (m == 6 and d >= 21) or m in [7, 8] or (m == 9 and d < 21):
            return "Invierno"
        else:
            return "Primavera"

class PedidoItem(models.Model):
    pedido = models.ForeignKey(Pedido, related_name='items', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True)
    color = models.ForeignKey(Color, on_delete=models.SET_NULL, null=True)
    talle = models.ForeignKey(Talle, on_delete=models.SET_NULL, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.cantidad} x {self.producto.nombre if self.producto else 'Producto eliminado'}"

    def get_subtotal(self):
        return self.precio_unitario * self.cantidad


class MetaMensual(models.Model):
    año = models.PositiveIntegerField(default=2026, verbose_name='Año')
    mes = models.PositiveIntegerField(verbose_name='Mes (1-12)')
    meta_ventas = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name='Meta de Ventas ($)')
    meta_pedidos = models.PositiveIntegerField(default=0, verbose_name='Meta de Pedidos')
    meta_visitas = models.PositiveIntegerField(default=0, verbose_name='Meta de Visitas')
    meta_ticket_promedio = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Meta Ticket Promedio ($)')

    class Meta:
        unique_together = ('año', 'mes')
        verbose_name = 'Meta Mensual'
        verbose_name_plural = 'Metas Mensuales'
        ordering = ['año', 'mes']

    def __str__(self):
        return f"Metas {self.mes}/{self.año}"


class RegistroVisita(models.Model):
    fecha = models.DateField(db_index=True, verbose_name='Fecha')
    visitas = models.PositiveIntegerField(default=0, verbose_name='Cantidad de Visitas')
    carritos_creados = models.PositiveIntegerField(default=0, verbose_name='Carritos Creados')

    class Meta:
        verbose_name = 'Registro de Visita'
        verbose_name_plural = 'Registros de Visitas'


class MovimientoStock(models.Model):
    """Cola de movimientos de stock para sincronización offline/online entre .exe y web."""
    ORIGEN_CHOICES = [
        ('local', 'App Windows (.exe)'),
        ('web', 'Tienda Web'),
    ]

    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    producto_codigo = models.CharField(max_length=50, db_index=True)
    color_nombre = models.CharField(max_length=50, blank=True, default='')
    talle_abbr = models.CharField(max_length=20, blank=True, default='')
    delta = models.IntegerField(help_text='Variación de stock (+ingreso, -venta)')
    motivo = models.CharField(max_length=120, blank=True, default='')
    origen = models.CharField(max_length=10, choices=ORIGEN_CHOICES, default='local')
    sincronizado = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'Movimiento de Stock'
        verbose_name_plural = 'Movimientos de Stock'
        ordering = ['created_at']

    def __str__(self):
        return f"{self.producto_codigo} ({self.delta:+d}) [{self.origen}]"


class Proveedor(models.Model):
    nombre = models.CharField(max_length=120, unique=True)
    telefono = models.CharField(max_length=40, blank=True, default='')
    email = models.EmailField(blank=True, default='')
    cuit = models.CharField(max_length=20, blank=True, default='')
    notas = models.TextField(blank=True, default='')
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Proveedor'
        verbose_name_plural = 'Proveedores'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class Venta(models.Model):
    """Venta unificada POS / Facturación interna con costo histórico y margen."""
    TIPO_COMPROBANTE = [
        ('TICKET', 'Ticket Interno'),
        ('FACTURA_INT', 'Factura Interna'),
        ('PRESUPUESTO', 'Presupuesto'),
        ('NC', 'Nota de Crédito'),
        ('ND', 'Nota de Débito'),
    ]
    MEDIO_PAGO = [
        ('EFECTIVO', 'Efectivo'),
        ('DEBITO', 'Tarjeta Débito'),
        ('CREDITO', 'Tarjeta Crédito'),
        ('TRANSFERENCIA', 'Transferencia'),
        ('MP', 'Mercado Pago'),
        ('QR', 'QR Mercado Pago'),
        ('CTA_CTE', 'Cuenta Corriente'),
        ('MIXTO', 'Pago dividido'),
    ]

    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    numero = models.CharField(max_length=30, unique=True, blank=True)
    tipo_comprobante = models.CharField(max_length=15, choices=TIPO_COMPROBANTE, default='TICKET')
    comprobante_referencia = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='comprobantes_relacionados',
    )
    detalle_comprobante = models.CharField(max_length=200, blank=True, default='')
    cliente = models.ForeignKey(Cliente, on_delete=models.SET_NULL, null=True, blank=True, related_name='ventas_pos')
    vendedor = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True)
    medio_pago = models.CharField(max_length=20, choices=MEDIO_PAGO, default='EFECTIVO')
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    descuento = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    costo_total_historico = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    margen_bruto = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    cae = models.CharField(max_length=30, blank=True, default='', help_text='Reservado para integración ARCA')
    estado = models.CharField(
        max_length=15,
        choices=[('COBRADA', 'Cobrada'), ('SUSPENDIDA', 'Suspendida'), ('PRESUPUESTO', 'Presupuesto'), ('ANULADA', 'Anulada')],
        default='COBRADA',
        db_index=True,
    )
    estado_fiscal = models.CharField(
        max_length=20,
        choices=[('INTERNA', 'Venta Interna'), ('PENDIENTE_ARCA', 'Pendiente ARCA'), ('AUTORIZADA_ARCA', 'Autorizada ARCA')],
        default='INTERNA',
    )
    sincronizado = models.BooleanField(default=False, db_index=True)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'Venta'
        verbose_name_plural = 'Ventas'
        ordering = ['-fecha']

    def __str__(self):
        return f"{self.tipo_comprobante} {self.numero or self.id} (${self.total})"


class VentaItem(models.Model):
    venta = models.ForeignKey(Venta, related_name='items', on_delete=models.CASCADE)
    producto = models.ForeignKey(Producto, on_delete=models.SET_NULL, null=True)
    color = models.ForeignKey(Color, on_delete=models.SET_NULL, null=True, blank=True)
    talle = models.ForeignKey(Talle, on_delete=models.SET_NULL, null=True, blank=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    costo_unitario_historico = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.cantidad}x {self.producto.nombre if self.producto else 'Producto'}"


class VentaPago(models.Model):
    """Cobro confirmado o saldo a cuenta, con origen y movimiento de caja únicos."""
    ESTADO_CHOICES = [
        ('CONFIRMADO', 'Confirmado'),
        ('PENDIENTE', 'Pendiente de cobro'),
    ]

    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    venta = models.ForeignKey(
        Venta,
        related_name='pagos',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    pedido = models.ForeignKey(
        'Pedido',
        related_name='pagos',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    cliente = models.ForeignKey(
        Cliente,
        related_name='pagos_caja',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    medio_pago = models.CharField(
        max_length=20,
        choices=[choice for choice in Venta.MEDIO_PAGO if choice[0] != 'MIXTO'],
        default='EFECTIVO',
    )
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    external_payment_id = models.CharField(max_length=50, blank=True, null=True)
    estado = models.CharField(max_length=12, choices=ESTADO_CHOICES, default='PENDIENTE')
    movimiento_caja = models.OneToOneField(
        'MovimientoCaja',
        related_name='pago',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(venta__isnull=False, pedido__isnull=True, cliente__isnull=True)
                    | models.Q(venta__isnull=True, pedido__isnull=False, cliente__isnull=True)
                    | models.Q(venta__isnull=True, pedido__isnull=True, cliente__isnull=False)
                ),
                name='ventapago_requires_single_origin',
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(estado='CONFIRMADO')
                    | models.Q(movimiento_caja__isnull=False)
                ),
                name='confirmed_ventapago_requires_cash_movement',
            ),
            models.UniqueConstraint(
                fields=['external_payment_id'],
                condition=models.Q(external_payment_id__isnull=False),
                name='unique_ventapago_provider_payment',
            ),
        ]

    def __str__(self):
        return f"{self.medio_pago}: ${self.monto}"


class ReintegroMercadoPago(models.Model):
    ESTADO_CHOICES = [
        ('PENDIENTE', 'Pendiente de conciliación'),
        ('APROBADO', 'Aprobado'),
        ('RECHAZADO', 'Rechazado'),
    ]

    venta_pago = models.ForeignKey(
        VentaPago,
        on_delete=models.PROTECT,
        related_name='reintegros',
    )
    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    external_refund_id = models.CharField(max_length=50, blank=True, default='')
    solicitado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    estado = models.CharField(
        max_length=12,
        choices=ESTADO_CHOICES,
        default='PENDIENTE',
    )
    detalle = models.CharField(max_length=240, blank=True, default='')
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha']


class VentaPosPendienteMercadoPago(models.Model):
    external_reference = models.UUIDField(unique=True, editable=False)
    items = models.JSONField()
    tipo_comprobante = models.CharField(max_length=15)
    descuento = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    vendedor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha_creacion']


class RubroCaja(models.Model):
    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    TIPO_CHOICES = [('INGRESO', 'Ingreso'), ('EGRESO', 'Egreso')]
    nombre = models.CharField(max_length=80)
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES, default='EGRESO')

    class Meta:
        verbose_name = 'Rubro de Caja'
        verbose_name_plural = 'Rubros de Caja'
        ordering = ['tipo', 'nombre']

    def __str__(self):
        return f"{self.nombre} ({self.tipo})"


class MovimientoCaja(models.Model):
    """Flujo de caja y tesorería vinculado automáticamente a ventas y gastos."""
    TIPO_CHOICES = [
        ('INGRESO', 'Ingreso'),
        ('EGRESO', 'Egreso / Gasto'),
    ]

    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES)
    rubro = models.ForeignKey(RubroCaja, on_delete=models.SET_NULL, null=True, blank=True, related_name='movimientos')
    legacy_uncategorized = models.BooleanField(default=False)
    concepto = models.CharField(max_length=160)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    medio_pago = models.CharField(max_length=20, default='EFECTIVO')
    venta = models.ForeignKey(Venta, on_delete=models.SET_NULL, null=True, blank=True, related_name='movimientos_caja')
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'Movimiento de Caja'
        verbose_name_plural = 'Movimientos de Caja'
        ordering = ['-fecha']
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(rubro__isnull=False)
                    | models.Q(legacy_uncategorized=True)
                ),
                name='cash_movement_requires_rubro',
            ),
        ]

    def __str__(self):
        return f"[{self.tipo}] {self.concepto} (${self.monto})"


class Vendedor(models.Model):
    nombre = models.CharField(max_length=100)
    telefono = models.CharField(max_length=40, blank=True, default='')
    comision = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Vendedor'
        verbose_name_plural = 'Vendedores'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class MovimientoVendedor(models.Model):
    external_id = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    vendedor = models.ForeignKey(Vendedor, on_delete=models.CASCADE, related_name='movimientos')
    venta = models.ForeignKey(Venta, on_delete=models.SET_NULL, null=True, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)
    concepto = models.CharField(max_length=160)
    monto = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = 'Movimiento de Vendedor'
        verbose_name_plural = 'Movimientos de Vendedores'
        ordering = ['-fecha']


class MovimientoCuentaCorriente(models.Model):
    TIPO_CHOICES = [('CARGO', 'Cargo'), ('PAGO', 'Pago')]
    external_id = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='movimientos_ctacte')
    venta = models.ForeignKey(Venta, on_delete=models.SET_NULL, null=True, blank=True)
    venta_pago = models.OneToOneField(
        VentaPago,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='movimiento_cuenta_corriente',
    )
    fecha = models.DateTimeField(auto_now_add=True)
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES, default='CARGO')
    concepto = models.CharField(max_length=160)
    monto = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = 'Movimiento Cuenta Corriente'
        verbose_name_plural = 'Movimientos Cuenta Corriente'
        ordering = ['-fecha']


class MovimientoProveedor(models.Model):
    TIPO_CHOICES = [('CARGO', 'Cargo'), ('PAGO', 'Pago')]
    external_id = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE, related_name='movimientos')
    documento = models.ForeignKey(
        'DocumentoProveedor',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='movimientos',
    )
    fecha = models.DateTimeField(auto_now_add=True)
    tipo = models.CharField(max_length=10, choices=TIPO_CHOICES, default='CARGO')
    concepto = models.CharField(max_length=160)
    monto = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        verbose_name = 'Movimiento de Proveedor'
        verbose_name_plural = 'Movimientos de Proveedores'
        ordering = ['-fecha']


class PedidoProveedor(models.Model):
    ESTADO_CHOICES = [('PENDIENTE', 'Pendiente'), ('RECIBIDO', 'Recibido'), ('CANCELADO', 'Cancelado')]
    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE, related_name='pedidos')
    fecha = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=20, choices=ESTADO_CHOICES, default='PENDIENTE')
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    notas = models.CharField(max_length=200, blank=True, default='')

    class Meta:
        verbose_name = 'Pedido a Proveedor'
        verbose_name_plural = 'Pedidos a Proveedores'
        ordering = ['-fecha']


class VencimientoProveedor(models.Model):
    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE, related_name='vencimientos')
    documento = models.ForeignKey(
        'DocumentoProveedor',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='vencimientos',
    )
    fecha_venc = models.DateField()
    concepto = models.CharField(max_length=140, blank=True, default='')
    monto = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    pagado = models.BooleanField(default=False)

    class Meta:
        verbose_name = 'Vencimiento de Proveedor'
        verbose_name_plural = 'Vencimientos de Proveedores'
        ordering = ['pagado', 'fecha_venc']


class DocumentoProveedor(models.Model):
    TIPO_CHOICES = [
        ('COMPROBANTE', 'Comprobante de compra'),
        ('COMPRA_ARTICULOS', 'Compra de artículos'),
        ('GASTO', 'Comprobante de gastos'),
    ]

    proveedor = models.ForeignKey(
        Proveedor,
        on_delete=models.PROTECT,
        related_name='documentos',
    )
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES)
    numero = models.CharField(max_length=60, blank=True, default='')
    fecha = models.DateField(default=timezone.localdate)
    vencimiento = models.DateField(null=True, blank=True)
    detalle = models.CharField(max_length=200, blank=True, default='')
    total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    registrado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['proveedor', 'numero'],
                condition=~models.Q(numero=''),
                name='unique_supplier_document_number',
            ),
        ]

    def __str__(self):
        return f'{self.get_tipo_display()} {self.numero or self.pk} - {self.proveedor}'


class DocumentoProveedorItem(models.Model):
    documento = models.ForeignKey(
        DocumentoProveedor,
        on_delete=models.CASCADE,
        related_name='items',
    )
    producto = models.ForeignKey(
        Producto,
        on_delete=models.PROTECT,
        related_name='compras',
    )
    color = models.ForeignKey(Color, on_delete=models.PROTECT)
    talle = models.ForeignKey(Talle, on_delete=models.PROTECT)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    costo_unitario = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ['id']


class Tarjeta(models.Model):
    nombre = models.CharField(max_length=60)
    cuotas = models.PositiveIntegerField(default=1)
    recargo = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Tarjeta / Plan'
        verbose_name_plural = 'Tarjetas y Planes'
        ordering = ['nombre', 'cuotas']

    def __str__(self):
        return f"{self.nombre} ({self.cuotas} cuotas)"


class Promocion(models.Model):
    nombre = models.CharField(max_length=100)
    descuento_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Promoción'
        verbose_name_plural = 'Promociones'
        ordering = ['-id']

    def __str__(self):
        return f"{self.nombre} (-{self.descuento_pct}%)"

