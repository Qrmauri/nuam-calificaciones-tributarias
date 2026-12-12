"""Aprovisionamiento explícito de cuentas ficticias, exclusivo del Oracle local."""
import json
import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction

from cuentas.models import Corredor, Usuario

CUENTAS = (
    ("operador_a", Usuario.Rol.OPERADOR, "Corredor Demo A"),
    ("revision_a", Usuario.Rol.REVISION, "Corredor Demo A"),
    ("operador_b", Usuario.Rol.OPERADOR, "Corredor Demo B"),
    ("revision_b", Usuario.Rol.REVISION, "Corredor Demo B"),
    ("administrador", Usuario.Rol.ADMIN, None),
)

# Nombre de la cuenta ADMIN en las bases creadas antes del cambio a administrador.
NOMBRE_ADMIN_ANTERIOR = "auditor"


class Command(BaseCommand):
    help = "Crea cinco cuentas ficticias y guarda sus contraseñas en un archivo privado nuevo."

    def add_arguments(self, parser):
        parser.add_argument("--archivo-credenciales", type=Path, required=True)

    def handle(self, *args, **options):
        if not settings.ORACLE_LOCAL_DEVELOPMENT:
            raise CommandError("Este comando solo se habilita en el perfil Oracle local.")
        target = options["archivo_credenciales"]
        try:
            stream = target.open("x", encoding="utf-8")
        except FileExistsError:
            raise CommandError("El archivo privado ya existe; no se reemplazan contraseñas.") from None
        except OSError:
            raise CommandError("No se pudo crear el archivo privado de credenciales.") from None
        try:
            with transaction.atomic(), stream:
                if Usuario.objects.filter(username=NOMBRE_ADMIN_ANTERIOR).exists():
                    raise CommandError("Ya existe la cuenta auditor, nombre anterior de administrador. No se creó otra: "
                                       "cámbiale el nombre en Administración → Usuarios.")
                if Usuario.objects.filter(username__in=[cuenta[0] for cuenta in CUENTAS]).exists():
                    raise CommandError("Ya existen cuentas con esos nombres; se conservan sin cambios.")
                if Corredor.objects.filter(nombre__in=["Corredor Demo A", "Corredor Demo B"]).exists():
                    raise CommandError("Ya existen corredores de demostración; se conservan sin cambios.")
                corredores = {
                    nombre: Corredor.objects.create(nombre=nombre)
                    for nombre in ("Corredor Demo A", "Corredor Demo B")
                }
                credenciales = []
                for username, rol, nombre in CUENTAS:
                    password = secrets.token_urlsafe(24)
                    user = Usuario(username=username, rol=rol, corredor=corredores.get(nombre))
                    validate_password(password, user=user)
                    Usuario.objects.create_user(
                        username=username, password=password, rol=rol, corredor=user.corredor
                    )
                    credenciales.append({"usuario": username, "rol": rol, "corredor": nombre, "password": password})
                json.dump({"entorno": "desarrollo local", "cuentas": credenciales}, stream, ensure_ascii=False, indent=2)
                stream.flush()
                target.chmod(0o600)
        except BaseException as exc:
            # Solo elimina el archivo creado exclusivamente por esta ejecución.
            stream.close()
            target.unlink(missing_ok=True)
            if isinstance(exc, (OSError, DatabaseError)):
                raise CommandError("Falló el aprovisionamiento; revisa el estado de la base antes de reintentar.") from None
            raise
        self.stdout.write("Creadas 5 cuentas de desarrollo; credenciales guardadas únicamente en el archivo privado.")
