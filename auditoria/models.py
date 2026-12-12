from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models

from calificaciones.models import Calificacion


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
        MODIFICA_MANUAL = "MODIFICA_MANUAL", "Modificación manual"
        ANULA_MANUAL = "ANULA_MANUAL", "Anulación manual"
        REACTIVA_MANUAL = "REACTIVA_MANUAL", "Reactivación manual"
        ALTA_BOLSA = "ALTA_BOLSA", "Ingreso de fuente Bolsa"
        ACTUALIZA_CATALOGO = "ACTUALIZA_CATALOGO", "Cambio de concepto del catálogo"
        ALTA_USUARIO = "ALTA_USUARIO", "Creación de usuario"
        ACTUALIZA_USUARIO = "ACTUALIZA_USUARIO", "Cambio de usuario o permisos"
        CLAVE_USUARIO = "CLAVE_USUARIO", "Restablecimiento de contraseña"
        ALTA_CORREDOR = "ALTA_CORREDOR", "Creación de corredor"
        ACTUALIZA_CORREDOR = "ACTUALIZA_CORREDOR", "Cambio de corredor"
        CONTEXTO_ADMIN = "CONTEXTO_ADMIN", "Selección de corredor de operación"

    class Entidad(models.TextChoices):
        CALIFICACION = "CALIFICACION", "Calificación"
        USUARIO = "USUARIO", "Usuario"
        CORREDOR = "CORREDOR", "Corredor"
        CONTEXTO = "CONTEXTO", "Contexto de operación"
        BOLSA = "BOLSA", "Fuente Bolsa"
        CATALOGO = "CATALOGO", "Catálogo de factores"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    corredor = models.ForeignKey("cuentas.Corredor", on_delete=models.PROTECT, null=True)
    calificacion = models.ForeignKey("calificaciones.Calificacion", on_delete=models.PROTECT, null=True)
    fecha = models.DateTimeField(auto_now_add=True)
    operacion = models.CharField(max_length=24, choices=Operacion.choices, default=Operacion.ALTA_MANUAL)
    entidad = models.CharField(max_length=16, choices=Entidad.choices, default=Entidad.CALIFICACION)
    objetivo_id = models.PositiveBigIntegerField(null=True)
    solicitud_id = models.UUIDField(null=True, unique=True, editable=False)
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
            models.CheckConstraint(condition=(models.Q(carga__isnull=True, fila_carga__isnull=True,
                                                         operacion__in=["ALTA_MANUAL", "MODIFICA_MANUAL", "ANULA_MANUAL", "REACTIVA_MANUAL"])
                                              | models.Q(carga__isnull=False, fila_carga__gte=2, fila_carga__isnull=False,
                                                         operacion__in=["ALTA_CSV", "ACTUALIZA_CSV"])
                                              | models.Q(entidad__in=["USUARIO", "CORREDOR", "CONTEXTO", "BOLSA", "CATALOGO"], carga__isnull=True,
                                                         fila_carga__isnull=True)), name="log_carga_fila_ck"),
            models.CheckConstraint(condition=(
                models.Q(entidad="CALIFICACION", corredor__isnull=False, calificacion__isnull=False, objetivo_id__isnull=True,
                         operacion__in=["ALTA_MANUAL", "ALTA_CSV", "ACTUALIZA_CSV", "MODIFICA_MANUAL", "ANULA_MANUAL", "REACTIVA_MANUAL"])
                | models.Q(entidad="BOLSA", corredor__isnull=True, calificacion__isnull=False,
                           objetivo_id__isnull=True, operacion="ALTA_BOLSA")
                | models.Q(entidad="CATALOGO", corredor__isnull=True, calificacion__isnull=True,
                           objetivo_id__isnull=False, operacion="ACTUALIZA_CATALOGO")
                | models.Q(entidad="USUARIO", corredor__isnull=True, calificacion__isnull=True, objetivo_id__isnull=False,
                           operacion__in=["ALTA_USUARIO", "ACTUALIZA_USUARIO", "CLAVE_USUARIO"])
                | models.Q(entidad="CORREDOR", corredor__isnull=True, calificacion__isnull=True, objetivo_id__isnull=False,
                           operacion__in=["ALTA_CORREDOR", "ACTUALIZA_CORREDOR"])
                | models.Q(entidad="CONTEXTO", corredor__isnull=True, calificacion__isnull=True, objetivo_id__isnull=False,
                           operacion="CONTEXTO_ADMIN")
            ), name="log_entidad_ck"),
        ]

    @property
    def cambio_estado(self):
        """«Vigente → Anulada» si la operación cambió el estado; vacío en las demás."""
        antes, despues = self.antes.get("estado"), self.despues.get("estado")
        if not antes or not despues or antes == despues:
            return ""
        nombres = dict(Calificacion.Estado.choices)
        return f"{nombres.get(antes, antes)} → {nombres.get(despues, despues)}"

    @property
    def solo_estado(self):
        return self.operacion in {self.Operacion.ANULA_MANUAL, self.Operacion.REACTIVA_MANUAL}

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionDenied("La auditoría solo admite inserciones.")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("La auditoría no se elimina.")
