"""Preparación auditada de un ADMIN existente, sin crear cuentas ni cambiar claves."""
from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction
from auditoria.services import AuditoriaService
from cuentas.admin_services import snapshot_usuario
from cuentas.models import Usuario


class Command(BaseCommand):
    help = "Configura el correo de un ADMIN existente antes de su primer ingreso con OTP. Requiere acceso al servidor."

    def add_arguments(self, parser):
        parser.add_argument("--usuario", required=True)
        parser.add_argument("--correo", required=True)

    def handle(self, *args, **options):
        with transaction.atomic():
            try:
                user = Usuario.objects.select_for_update().get(username=options["usuario"], rol="ADMIN", is_active=True)
            except Usuario.DoesNotExist:
                raise CommandError("Se requiere un ADMIN activo existente.") from None
            antes = snapshot_usuario(user)
            user.email = options["correo"].strip()
            if not user.email:
                raise CommandError("Se requiere un correo válido.")
            try:
                user.full_clean()
            except ValidationError:
                raise CommandError("Revisa el correo y la configuración de la cuenta.") from None
            user.version_acceso += 1
            user.save(update_fields=["email", "version_acceso"])
            AuditoriaService.registrar_administrativa(usuario_id=user.pk, entidad="USUARIO", objetivo_id=user.pk,
                operacion="ACTUALIZA_USUARIO", antes=antes,
                despues={**snapshot_usuario(user), "origen": "comando_configurar_correo_otp"})
        self.stdout.write("Correo configurado. Las sesiones y verificaciones anteriores quedan invalidadas.")
