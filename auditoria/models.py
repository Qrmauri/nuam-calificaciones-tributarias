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
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    corredor = models.ForeignKey("cuentas.Corredor", on_delete=models.PROTECT)
    calificacion = models.ForeignKey("calificaciones.Calificacion", on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    operacion = models.CharField(max_length=16, default="ALTA_MANUAL")
    antes = models.JSONField(default=dict)
    despues = models.JSONField()
    objects = SoloInsercionQuerySet.as_manager()

    class Meta:
        db_table = "LOG_OPERACION"
        ordering = ["-fecha", "-pk"]
        indexes = [models.Index(fields=["corredor", "fecha"], name="log_corredor_fecha_ix")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("La auditoría solo admite inserciones.")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("La auditoría no se elimina.")
