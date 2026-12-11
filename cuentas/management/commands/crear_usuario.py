from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from cuentas.models import Usuario


class Command(BaseCommand):
    help = "Crea una cuenta de negocio; solicita contraseña sin mostrarla ni usar argumentos."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--rol", required=True, choices=Usuario.Rol.values)
        parser.add_argument("--corredor", type=int)

    def handle(self, *args, **options):
        user = Usuario(
            username=options["username"], rol=options["rol"], corredor_id=options["corredor"]
        )
        try:
            user.full_clean(exclude=["password"], validate_unique=False, validate_constraints=False)
        except ValidationError as exc:
            raise CommandError("Usuario, rol o corredor no válidos.") from exc
        if Usuario.objects.filter(username=user.username).exists():
            raise CommandError("El nombre de usuario ya existe.")
        password = getpass("Contraseña: ")
        confirmation = getpass("Repite la contraseña: ")
        if password != confirmation:
            raise CommandError("Las contraseñas no coinciden.")
        try:
            validate_password(password, user=user)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        with transaction.atomic():
            Usuario.objects.create_user(
                username=user.username,
                password=password,
                rol=user.rol,
                corredor_id=user.corredor_id,
            )
        self.stdout.write("Usuario creado. Contraseña almacenada con hash de Django.")
