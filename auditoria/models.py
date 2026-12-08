from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models


class SoloInsercionQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionDenied("La auditoría solo admite inserciones.")

    def delete(self):
        raise PermissionDenied("La auditoría no se elimina.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise PermissionDenied("La auditoría solo admite inserciones.")


class LogOperacion(models.Model):
    class Operacion(models.TextChoices):
        ALTA_MANUAL = "ALTA_MANUAL", "Alta manual"
        ALTA_CSV = "ALTA_CSV", "Alta por archivo"
        ACTUALIZA_CSV = "ACTUALIZA_CSV", "Actualización por archivo"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    corredor = models.ForeignKey("cuentas.Corredor", on_delete=models.PROTECT)
    calificacion = models.ForeignKey("calificaciones.Calificacion", on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    operacion = models.CharField(max_length=16, choices=Operacion.choices, default=Operacion.ALTA_MANUAL)
    carga = models.ForeignKey("cargas.Carga", on_delete=models.PROTECT, null=True)
    fila_carga = models.PositiveIntegerField(null=True)
    antes = models.JSONField(default=dict)
    despues = models.JSONField()
    objects = SoloInsercionQuerySet.as_manager()

    class Meta:
        db_table = "LOG_OPERACION"
        ordering = ["-fecha", "-pk"]
        indexes = [models.Index(fields=["corredor", "fecha"], name="log_corredor_fecha_ix")]
        constraints = [
            models.UniqueConstraint(fields=["carga", "fila_carga"], name="log_carga_fila_uk"),
            models.CheckConstraint(condition=(models.Q(carga__isnull=True, fila_carga__isnull=True, operacion="ALTA_MANUAL")
                                              | models.Q(carga__isnull=False, fila_carga__gte=2, fila_carga__isnull=False,
                                                         operacion__in=["ALTA_CSV", "ACTUALIZA_CSV"])), name="log_carga_fila_ck"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("La auditoría solo admite inserciones.")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("La auditoría no se elimina.")
