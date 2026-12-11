from django.core.management.base import BaseCommand, CommandError

from calificaciones.bolsa import crear_fuente_demo
from cuentas.models import Usuario


class Command(BaseCommand):
    help = "Crea tres fuentes ficticias de Bolsa con su auditoría; no importa datos reales."

    def add_arguments(self, parser):
        parser.add_argument("--actor", required=True, help="Cuenta ADMIN responsable de la demostración")
        parser.add_argument("--confirmar", action="store_true")

    def handle(self, *args, **options):
        if not options["confirmar"]:
            raise CommandError("Se requiere --confirmar sobre un entorno de desarrollo.")
        try:
            actor = Usuario.objects.get(username=options["actor"], rol="ADMIN", is_active=True)
        except Usuario.DoesNotExist as error:
            raise CommandError("Se requiere una cuenta ADMIN activa.") from error
        creadas = 0
        for nombre, f8, f19 in (("SIM-A", "0.6", "0.4"), ("SIM-B", "0.25", "0.5"), ("SIM-C", "0.1", "0.2")):
            _, creada = crear_fuente_demo(actor, nombre, f8, f19)
            creadas += int(creada)
        self.stdout.write(self.style.SUCCESS(f"Fuentes ficticias creadas: {creadas}. Las anteriores se conservan sin cambios."))
