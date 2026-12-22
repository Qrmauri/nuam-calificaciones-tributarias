from uuid import uuid4

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Carga(models.Model):
    class Estado(models.TextChoices):
        VALIDANDO = "VALIDANDO", "Preparando informe"
        LISTA = "LISTA", "Lista para confirmar"
        SIN_VALIDAS = "SIN_VALIDAS", "Sin filas válidas"
        ERROR_INFORME = "ERROR_INFORME", "Informe no disponible"
        PROCESANDO = "PROCESANDO", "Procesando"
        PAUSADA = "PAUSADA", "Pendiente de reanudar"
        COMPLETADA = "COMPLETADA", "Completada"
        CANCELADA = "CANCELADA", "Cancelada"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    corredor = models.ForeignKey("cuentas.Corredor", on_delete=models.PROTECT)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    tipo = models.CharField(max_length=8, choices=(("MONTOS", "Montos"), ("FACTORES", "Factores")))
    nombre_archivo = models.CharField(max_length=200)
    hash_archivo = models.CharField(max_length=64)
    hash_informe = models.CharField(max_length=64)
    version_csv = models.CharField(max_length=32)
    version_reglas = models.CharField(max_length=32)
    estado = models.CharField(max_length=16, choices=Estado.choices, default=Estado.VALIDANDO)
    total_leidas = models.PositiveIntegerField()
    total_validas = models.PositiveIntegerField()
    rechazadas_validacion = models.PositiveIntegerField()
    total_creadas = models.PositiveIntegerField(default=0)
    total_actualizadas = models.PositiveIntegerField(default=0)
    total_rechazadas = models.PositiveIntegerField(default=0)
    creada_en = models.DateTimeField(auto_now_add=True)
    actualizada_en = models.DateTimeField(auto_now=True)
    terminada_en = models.DateTimeField(null=True)
    token_proceso = models.UUIDField(null=True, editable=False)
    bloqueo_hasta = models.DateTimeField(null=True, editable=False)

    @property
    def pendientes(self):
        return self.total_leidas - self.total_creadas - self.total_actualizadas - self.total_rechazadas - self.canceladas

    @property
    def canceladas(self):
        return self.total_validas if self.estado == self.Estado.CANCELADA else 0

    class Meta:
        db_table = "CARGA"
        ordering = ["-creada_en", "pk"]
        indexes = [models.Index(fields=["corredor", "creada_en"], name="carga_corredor_fecha_ix"),
                   models.Index(fields=["corredor", "hash_archivo"], name="carga_corredor_hash_ix")]
        constraints = [
            models.CheckConstraint(condition=Q(total_leidas=F("total_validas") + F("rechazadas_validacion")), name="carga_lectura_ck"),
            models.CheckConstraint(condition=Q(total_leidas__gte=F("total_creadas") + F("total_actualizadas") + F("total_rechazadas")), name="carga_totales_ck"),
            # CAR-01: el total de rechazos incluye los de la revisión previa.
            models.CheckConstraint(condition=Q(total_rechazadas__gte=F("rechazadas_validacion")), name="carga_rechazos_ck"),
        ]
