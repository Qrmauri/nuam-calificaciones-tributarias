"""LogOperacion: registro de solo inserción (HU11, RN05)."""

from django.conf import settings
from django.db import models


class Operacion(models.TextChoices):
    INGRESO = "INGRESO", "Ingreso"
    MODIFICACION = "MODIFICACION", "Modificación"
    ANULACION = "ANULACION", "Anulación"


class LogInmutableError(Exception):
    pass


class LogOperacion(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    corredor = models.ForeignKey(
        "cuentas.Corredor", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    calificacion = models.ForeignKey(
        "calificaciones.Calificacion", on_delete=models.PROTECT, related_name="log"
    )
    # HU11 esc. 1: cada fila confirmada de una carga conserva la referencia común.
    carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, null=True, blank=True, related_name="log")
    fecha_hora = models.DateTimeField(auto_now_add=True, db_index=True)
    operacion = models.CharField(max_length=12, choices=Operacion.choices)
    metodo_ingreso = models.CharField(max_length=8, blank=True)
    llave = models.JSONField()
    valores_anteriores = models.JSONField(null=True, blank=True)
    valores_nuevos = models.JSONField(null=True, blank=True)

    class Meta:
        verbose_name = "registro de operación"
        verbose_name_plural = "log de operaciones"
        ordering = ["-fecha_hora", "-id"]
        default_permissions = ("add", "view")

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise LogInmutableError("El log de operaciones no se puede modificar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise LogInmutableError("El log de operaciones no se puede eliminar.")
