from django.core.management.base import BaseCommand
from cuentas.schema_guard import comprobar_esquema


class Command(BaseCommand):
    help = "Comprueba compatibilidad del esquema sin modificar tablas ni datos."

    def handle(self, *args, **options):
        comprobar_esquema()
        self.stdout.write(self.style.SUCCESS("Esquema compatible con las migraciones unificadas."))
