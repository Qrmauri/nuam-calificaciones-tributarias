from django.db import models

from catalogo.factores import MERCADOS


class Calificacion(models.Model):
    class Origen(models.TextChoices):
        CORREDOR = "CORREDOR", "Corredor"
        SISTEMA = "SISTEMA", "Bolsa"

    class Estado(models.TextChoices):
        VIGENTE = "VIGENTE", "Vigente"
        ANULADA = "ANULADA", "Anulada"

    class Metodo(models.TextChoices):
        MONTOS = "MONTOS", "Montos"
        FACTORES = "FACTORES", "Factores directos"

    corredor = models.ForeignKey("cuentas.Corredor", on_delete=models.PROTECT, null=True, blank=True)
    origen = models.CharField(max_length=8, choices=Origen.choices, default=Origen.CORREDOR)
    estado = models.CharField(max_length=7, choices=Estado.choices, default=Estado.VIGENTE)
    solicitud_id = models.UUIDField(unique=True, editable=False)
    ejercicio = models.PositiveSmallIntegerField()
    mercado = models.CharField(max_length=3, choices=MERCADOS)
    instrumento = models.CharField(max_length=50)
    fecha_pago = models.DateField()
    secuencia = models.PositiveBigIntegerField(editable=False)
    numero_dividendo = models.PositiveBigIntegerField(default=0)
    valor_historico = models.PositiveBigIntegerField()
    descripcion = models.CharField(max_length=200)
    acogido_isfut = models.BooleanField(default=False)
    no_inscrito = models.BooleanField(default=False)
    factores_editados = models.BooleanField(default=False)
    factor_actualizacion = models.DecimalField(max_digits=18, decimal_places=8, default=0)
    metodo_ingreso = models.CharField(max_length=8, choices=Metodo.choices)
    canal_ingreso = models.CharField(max_length=7, choices=(("MANUAL", "Ingreso manual"), ("ARCHIVO", "Archivo"),
        ("AJUSTE", "Modificación manual"), ("SISTEMA", "Bolsa")), default="MANUAL")
    tipo_sociedad = models.CharField(max_length=1, choices=(("A", "A"), ("C", "C")), blank=True, null=True)
    version = models.PositiveIntegerField(default=1)
    ultima_carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, null=True)
    base_calculo = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    suma_f8_f19 = models.DecimalField(max_digits=9, decimal_places=8)
    version_reglas = models.CharField(max_length=32)
    creada_en = models.DateTimeField(auto_now_add=True)
    modificada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "CALIFICACION"
        ordering = ["-creada_en", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["corredor", "ejercicio", "mercado", "instrumento", "fecha_pago", "secuencia"],
                name="calificacion_evento_uk",
            ),
            models.CheckConstraint(condition=models.Q(ejercicio__gte=1000, ejercicio__lte=9999), name="calif_ejercicio_ck"),
            models.CheckConstraint(condition=models.Q(mercado__in=["ACC", "CFI", "FMU"]), name="calif_mercado_ck"),
            models.CheckConstraint(
                condition=(models.Q(canal_ingreso="MANUAL", secuencia__gt=10000, secuencia__lte=9999999999)
                           | models.Q(canal_ingreso__in=["ARCHIVO", "AJUSTE", "SISTEMA"], secuencia__lte=9999999999)), name="calif_secuencia_ck"),
            models.CheckConstraint(condition=(models.Q(origen="CORREDOR", corredor__isnull=False,
                canal_ingreso__in=["MANUAL", "ARCHIVO", "AJUSTE"]) | models.Q(origen="SISTEMA", corredor__isnull=True,
                canal_ingreso="SISTEMA", estado="VIGENTE")), name="calif_origen_corredor_ck"),
            models.CheckConstraint(condition=models.Q(estado__in=["VIGENTE", "ANULADA"]), name="calif_estado_ck"),
            models.CheckConstraint(condition=models.Q(tipo_sociedad__isnull=True) | models.Q(tipo_sociedad__in=["A", "C"]), name="calif_sociedad_ck"),
            models.CheckConstraint(condition=models.Q(version__gte=1, version__lte=999999), name="calif_version_ck"),
            models.CheckConstraint(condition=models.Q(valor_historico__lte=9999999999, numero_dividendo__lte=9999999999), name="calif_enteros_ck"),
            models.CheckConstraint(condition=models.Q(factor_actualizacion__gte=0), name="calif_actualizacion_ck"),
            models.CheckConstraint(condition=models.Q(suma_f8_f19__gte=0, suma_f8_f19__lte=1), name="calif_suma_ck"),
            models.CheckConstraint(
                condition=(models.Q(metodo_ingreso="MONTOS", base_calculo__isnull=False, base_calculo__gt=0)
                           | models.Q(metodo_ingreso="FACTORES", base_calculo__isnull=True)),
                name="calif_metodo_base_ck",
            ),
        ]
        indexes = [models.Index(fields=["corredor", "ejercicio", "mercado"], name="calif_busqueda_ix")]


class FactorCalificacion(models.Model):
    calificacion = models.ForeignKey(Calificacion, on_delete=models.PROTECT, related_name="factores")
    numero = models.PositiveSmallIntegerField()
    valor = models.DecimalField(max_digits=9, decimal_places=8)
    monto = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    editado_manual = models.BooleanField(default=False)

    class Meta:
        db_table = "FACTOR_CALIFICACION"
        ordering = ["numero"]
        constraints = [
            models.UniqueConstraint(fields=["calificacion", "numero"], name="factor_calificacion_uk"),
            models.CheckConstraint(condition=models.Q(numero__gte=8, numero__lte=33), name="factor_numero_ck"),
            models.CheckConstraint(condition=models.Q(valor__gte=0, valor__lte=1), name="factor_valor_ck"),
            models.CheckConstraint(condition=models.Q(monto__isnull=True) | models.Q(monto__gte=0), name="factor_monto_ck"),
        ]
