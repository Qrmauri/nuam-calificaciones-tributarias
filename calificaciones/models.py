"""Calificaciones tributarias: versión de Bolsa (Sistema) o local del corredor."""

from django.db import models

from catalogo.models import Factor


class Mercado(models.TextChoices):
    # Códigos de 3 caracteres (hoja 3.1). ACC aparece en PF-01; CFI y FMU son propuesta.
    ACCIONES = "ACC", "Acciones"
    CFI = "CFI", "CFI"
    FONDOS_MUTUOS = "FMU", "Fondos mutuos"


class Origen(models.TextChoices):
    SISTEMA = "SISTEMA", "Sistema"
    MANUAL = "MANUAL", "Corredor – manual"
    ARCHIVO = "ARCHIVO", "Corredor – archivo"


class MetodoIngreso(models.TextChoices):
    MONTOS = "MONTOS", "Montos"
    FACTORES = "FACTORES", "Factores"


class Estado(models.TextChoices):
    VIGENTE = "VIGENTE", "Vigente"
    ANULADA = "ANULADA", "Anulada"


class TipoSociedad(models.TextChoices):
    ABIERTA = "A", "A"
    CERRADA = "C", "C"


LLAVE = ("corredor", "ejercicio", "mercado", "instrumento", "fecha_pago", "secuencia")
# HU02: el ingreso manual asigna secuencias superiores a 10.000.
SECUENCIA_MANUAL_MINIMA = 10001


class Calificacion(models.Model):
    corredor = models.ForeignKey(
        "cuentas.Corredor",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="calificaciones",
        help_text="Nulo para las calificaciones de Bolsa (origen Sistema).",
    )
    origen = models.CharField(max_length=8, choices=Origen.choices)
    metodo_ingreso = models.CharField(max_length=8, choices=MetodoIngreso.choices)
    ejercicio = models.PositiveSmallIntegerField()
    mercado = models.CharField(max_length=3, choices=Mercado.choices)
    instrumento = models.CharField(max_length=50)
    fecha_pago = models.DateField("fecha de pago")
    secuencia = models.PositiveBigIntegerField()
    numero_dividendo = models.PositiveBigIntegerField("número de dividendo", default=0)
    descripcion = models.CharField("descripción", max_length=200)
    tipo_sociedad = models.CharField(max_length=1, choices=TipoSociedad.choices, blank=True)
    valor_historico = models.PositiveBigIntegerField("valor histórico")
    acogido_isfut = models.BooleanField("acogido a ISFUT", default=False)
    no_inscrito = models.BooleanField(default=False)
    factor_actualizacion = models.DecimalField(max_digits=18, decimal_places=8, default=0)
    base_calculo = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    factores_editados = models.BooleanField(default=False)
    estado = models.CharField(max_length=7, choices=Estado.choices, default=Estado.VIGENTE)
    version = models.PositiveIntegerField(default=1)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "calificación"
        verbose_name_plural = "calificaciones"
        ordering = ["ejercicio", "mercado", "instrumento", "fecha_pago", "secuencia"]
        constraints = [
            models.UniqueConstraint(fields=LLAVE, name="calificacion_llave_hu09"),
            # Bolsa nunca tiene corredor; una versión local siempre lo tiene.
            models.CheckConstraint(
                condition=(
                    models.Q(origen="SISTEMA", corredor__isnull=True)
                    | (~models.Q(origen="SISTEMA") & models.Q(corredor__isnull=False))
                ),
                name="calificacion_origen_corredor",
            ),
            models.CheckConstraint(
                condition=models.Q(ejercicio__gte=1900, ejercicio__lte=9999),
                name="calificacion_ejercicio_4_digitos",
            ),
        ]
        indexes = [models.Index(fields=["corredor", "ejercicio", "mercado"], name="calif_corredor_ej_merc")]

    def __str__(self):
        return f"{self.instrumento} {self.fecha_pago:%d-%m-%Y} #{self.secuencia}"

    @property
    def es_local(self):
        return self.corredor_id is not None

    def llave(self):
        return {
            "corredor": self.corredor_id,
            "ejercicio": self.ejercicio,
            "mercado": self.mercado,
            "instrumento": self.instrumento,
            "fecha_pago": self.fecha_pago.isoformat(),
            "secuencia": self.secuencia,
        }


class CalificacionValor(models.Model):
    calificacion = models.ForeignKey(Calificacion, on_delete=models.CASCADE, related_name="valores")
    factor = models.ForeignKey(Factor, on_delete=models.PROTECT)
    monto = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    # 9 posiciones: 1 entero y 8 decimales (hoja 3.1).
    valor = models.DecimalField(max_digits=9, decimal_places=8, null=True, blank=True)
    editado_manual = models.BooleanField(default=False)

    class Meta:
        verbose_name = "valor de calificación"
        verbose_name_plural = "valores de calificación"
        constraints = [
            models.UniqueConstraint(fields=("calificacion", "factor"), name="valor_unico_por_factor"),
            models.CheckConstraint(
                condition=models.Q(valor__isnull=True) | models.Q(valor__gte=0, valor__lte=1),
                name="valor_factor_entre_0_y_1",
            ),
        ]
