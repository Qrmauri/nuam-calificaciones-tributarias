from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from cuentas.models import Corredor


class Command(BaseCommand):
    help = "Crea un corredor en el esquema Oracle configurado (aprovisionamiento local)."

    def add_arguments(self, parser):
        parser.add_argument("--nombre", required=True)

    def handle(self, *args, **options):
        nombre = options["nombre"].strip()
        if not nombre or len(nombre) > 100:
            raise CommandError("El nombre debe contener entre 1 y 100 caracteres.")
        with transaction.atomic():
            corredor = Corredor.objects.create(nombre=nombre)
        self.stdout.write(f"Corredor creado con ID {corredor.pk}.")
