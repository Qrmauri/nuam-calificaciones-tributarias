from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from cuentas.models import Usuario, AutenticadorTOTP
from cuentas.totp import auditar


class Command(BaseCommand):
    help = 'Recuperación por el responsable con acceso al servidor: revoca TOTP y sesiones; no cambia claves.'

    def add_arguments(self, parser):
        parser.add_argument('--usuario', required=True)

    def handle(self, *args, **options):
        with transaction.atomic():
            try:
                user = Usuario.objects.select_for_update().get(username=options['usuario'], is_active=True)
                record = AutenticadorTOTP.objects.select_for_update().get(usuario=user)
            except (Usuario.DoesNotExist, AutenticadorTOTP.DoesNotExist):
                raise CommandError('No se encontró una cuenta activa con configuración del autenticador.') from None
            record.activo = False
            record.secreto_cifrado = record.pendiente_cifrado = record.pendiente_firma = record.pendiente_hasta = None
            record.ultimo_paso, record.errores, record.bloqueo_hasta = -1, 0, None
            record.save()
            auditar(user, 'TOTP_RECUPERACION_LOCAL')
        self.stdout.write('Autenticador revocado y sesiones invalidadas. Se conserva el método anterior y la contraseña.')
