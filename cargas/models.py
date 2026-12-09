"""Cabecera CARGA en Oracle. El detalle por fila (antes CARGA_FILA/CARGA_ERROR)
vive en MongoDB como informe de validación (colección informes_carga)."""

from django.conf import settings
from django.db import models


class Carga(models.Model):
    class Tipo(models.TextChoices):
        FACTORES = "FACTORES", "Factores"
        MONTOS = "MONTOS", "Montos (DJ1948)"

    class Estado(models.TextChoices):
        PREVIA = "PREVIA", "En previsualización"
        PROCESANDO = "PROCESANDO", "Procesando"
        CONFIRMADA = "CONFIRMADA", "Confirmada"
        CANCELADA = "CANCELADA", "Cancelada"

    corredor = models.ForeignKey("cuentas.Corredor", on_delete=models.PROTECT, related_name="cargas")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cargas")
    tipo = models.CharField(max_length=8, choices=Tipo.choices, default=Tipo.FACTORES)
    nombre_archivo = models.CharField(max_length=255)
    hash_archivo = models.CharField(max_length=64, db_index=True)
    fecha_hora = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PREVIA)
    leidas = models.PositiveIntegerField(default=0)
    rechazadas = models.PositiveIntegerField(default=0)
    a_crear = models.PositiveIntegerField(default=0)
    a_actualizar = models.PositiveIntegerField(default=0)
    creadas = models.PositiveIntegerField(default=0)
    actualizadas = models.PositiveIntegerField(default=0)
    fallidas = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-fecha_hora"]

    def __str__(self):
        return f"Carga {self.pk} · {self.nombre_archivo}"
