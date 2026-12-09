"""Usuarios del negocio: rol y corredor asociado.

Se define antes de la primera migración porque Django no permite cambiar
AUTH_USER_MODEL de forma sencilla una vez creadas las tablas.
"""

from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Corredor(models.Model):
    rut = models.CharField("RUT", max_length=12, unique=True)
    razon_social = models.CharField("razón social", max_length=200)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "corredor"
        verbose_name_plural = "corredores"
        ordering = ["razon_social"]

    def __str__(self):
        return f"{self.razon_social} ({self.rut})"


class UsuarioManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # Un superusuario técnico no pertenece a un corredor: se crea como ADMIN.
        extra_fields.setdefault("rol", Usuario.Rol.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class Permiso:
    """Matriz de permisos propuesta (informe Eval 2, sección 5.1; pendiente D05)."""

    CONSULTAR = "consultar"
    INGRESAR = "ingresar"
    MODIFICAR = "modificar"
    ANULAR = "anular"
    VER_LOG = "ver_log"
    VER_LOG_GLOBAL = "ver_log_global"
    CARGAR = "cargar"


MATRIZ_PERMISOS = {
    "OPERADOR": {Permiso.CONSULTAR, Permiso.INGRESAR, Permiso.CARGAR},
    "REVISION": {Permiso.CONSULTAR, Permiso.MODIFICAR, Permiso.ANULAR, Permiso.VER_LOG},
    "ADMIN": {Permiso.VER_LOG, Permiso.VER_LOG_GLOBAL},
}


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        OPERADOR = "OPERADOR", "Operador"
        REVISION = "REVISION", "Revisión"
        ADMIN = "ADMIN", "Administrador"

    rol = models.CharField(max_length=10, choices=Rol.choices, default=Rol.OPERADOR)
    # PROTECT: no se puede borrar un corredor con usuarios; se desactiva.
    corredor = models.ForeignKey(
        Corredor,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="usuarios",
    )

    # Bloqueo ante intentos fallidos repetidos (informe Eval 2, sección 5.3).
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)

    objects = UsuarioManager()

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        constraints = [
            # Solo ADMIN puede existir sin corredor; el resto siempre opera sobre uno.
            models.CheckConstraint(
                condition=models.Q(rol="ADMIN") | models.Q(corredor__isnull=False),
                name="usuario_corredor_requerido_salvo_admin",
            ),
        ]

    def clean(self):
        super().clean()
        if self.rol != self.Rol.ADMIN and self.corredor_id is None:
            raise ValidationError({"corredor": "Solo un administrador puede no tener corredor."})

    def tiene_permiso(self, permiso):
        return self.is_active and permiso in MATRIZ_PERMISOS.get(self.rol, set())

    def esta_bloqueado(self, ahora=None):
        ahora = ahora or timezone.now()
        return self.bloqueado_hasta is not None and self.bloqueado_hasta > ahora
