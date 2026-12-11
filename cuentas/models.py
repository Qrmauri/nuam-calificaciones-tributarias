from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.crypto import salted_hmac
from django.utils import timezone


class Corredor(models.Model):
    nombre = models.CharField(max_length=100)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "CORREDOR"
        ordering = ["nombre", "pk"]

    def __str__(self):
        return self.nombre


class UsuarioManager(UserManager):
    def _create_user_object(self, username, email, password, **extra_fields):
        user = super()._create_user_object(username, email, password, **extra_fields)
        user.clean()
        return user

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("rol", Usuario.Rol.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        OPERADOR = "OPERADOR", "Operador"
        REVISION = "REVISION", "Revisión"
        ADMIN = "ADMIN", "Administrador del sistema"

    rol = models.CharField(max_length=8, choices=Rol.choices, default=Rol.OPERADOR)
    version_acceso = models.PositiveIntegerField(default=1)
    intentos_fallidos = models.PositiveIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    corredor = models.ForeignKey(
        Corredor, on_delete=models.PROTECT, null=True, blank=True, related_name="usuarios"
    )
    objects = UsuarioManager()

    class Meta:
        db_table = "USUARIO"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(rol="ADMIN", corredor__isnull=True)
                    | models.Q(rol__in=["OPERADOR", "REVISION"], corredor__isnull=False)
                ),
                name="usuario_rol_corredor_ck",
            )
        ]

    def clean(self):
        super().clean()
        if self.rol not in self.Rol.values:
            raise ValidationError({"rol": "Rol no permitido."})
        if self.rol == self.Rol.ADMIN and self.corredor_id is not None:
            raise ValidationError({"corredor": "El administrador global no tiene corredor."})
        if self.rol != self.Rol.ADMIN and self.corredor_id is None:
            raise ValidationError({"corredor": "El operador y revisión requieren corredor."})

    def _get_session_auth_hash(self, secret=None):
        # Una modificación de permisos incrementa la versión e invalida sesiones antiguas.
        return salted_hmac("cuentas.Usuario.sesion", f"{self.password}:{self.version_acceso}",
                           secret=secret, algorithm="sha256").hexdigest()

    def esta_bloqueado(self):
        return self.bloqueado_hasta is not None and self.bloqueado_hasta > timezone.now()
