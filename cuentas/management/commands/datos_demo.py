"""Datos ficticios para desarrollo y la presentación. No usar con datos reales."""

import secrets
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from calificaciones.models import Calificacion, CalificacionValor, MetodoIngreso, Origen
from catalogo.models import NUMEROS_FACTOR
from cuentas.models import Corredor, Usuario

USUARIOS = (
    ("operador_a", Usuario.Rol.OPERADOR, "A"),
    ("revision_a", Usuario.Rol.REVISION, "A"),
    ("operador_b", Usuario.Rol.OPERADOR, "B"),
    ("revision_b", Usuario.Rol.REVISION, "B"),
    ("auditor", Usuario.Rol.ADMIN, None),
)


class Command(BaseCommand):
    help = "Crea corredores, usuarios y calificaciones de Bolsa ficticias (solo desarrollo)."

    def add_arguments(self, parser):
        parser.add_argument("--confirmar", action="store_true", help="Requerido: confirma que es una base de desarrollo.")

    def handle(self, *args, **options):
        if not options["confirmar"]:
            raise CommandError("Use --confirmar solo en una base de desarrollo.")
        if Usuario.objects.filter(username__in=[u for u, _, _ in USUARIOS]).exists():
            raise CommandError("Los usuarios de demostración ya existen; no se modifican.")
        with transaction.atomic():
            corredores = {
                "A": Corredor.objects.create(rut="76.111.111-1", razon_social="Corredor Demo A"),
                "B": Corredor.objects.create(rut="76.222.222-2", razon_social="Corredor Demo B"),
            }
            credenciales = []
            for username, rol, letra in USUARIOS:
                clave = secrets.token_urlsafe(12)
                Usuario.objects.create_user(
                    username=username, password=clave, rol=rol, corredor=corredores.get(letra)
                )
                credenciales.append((username, rol, clave))
            self._bolsa()
        self.stdout.write("Usuarios creados (las contraseñas no se vuelven a mostrar):")
        for username, rol, clave in credenciales:
            self.stdout.write(f"  {username:<12} {rol:<9} {clave}")

    def _bolsa(self):
        ejemplos = (
            ("SIM-A", Decimal("0.60000000"), Decimal("0.40000000")),
            ("SIM-B", Decimal("0.25000000"), Decimal("0.50000000")),
            ("SIM-C", Decimal("0.10000000"), Decimal("0.20000000")),
        )
        for instrumento, f8, f19 in ejemplos:
            calificacion = Calificacion.objects.create(
                origen=Origen.SISTEMA,
                metodo_ingreso=MetodoIngreso.FACTORES,
                ejercicio=2026,
                mercado="ACC",
                instrumento=instrumento,
                fecha_pago=date(2026, 11, 12),
                secuencia=1,
                descripcion=f"Dividendo ficticio {instrumento}",
                valor_historico=100,
            )
            valores = {n: Decimal(0) for n in NUMEROS_FACTOR if n < 34}
            valores.update({8: f8, 19: f19})
            CalificacionValor.objects.bulk_create(
                CalificacionValor(calificacion=calificacion, factor_id=n, valor=valores.get(n))
                for n in NUMEROS_FACTOR
            )
