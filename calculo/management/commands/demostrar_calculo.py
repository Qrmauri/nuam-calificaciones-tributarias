import json

from django.core.management.base import BaseCommand

from calculo.services import CalculoFactoresService
from calculo.validation import FACTORES_BASE


class Command(BaseCommand):
    help = "Demuestra el cálculo con datos ficticios, sin consultar ni escribir bases de datos."

    def handle(self, *args, **options):
        # Estos ceros son datos explícitos del ejemplo, no una regla para campos vacíos.
        montos = {numero: "0" for numero in FACTORES_BASE}
        montos.update({8: "60", 19: "40", 25: "20"})
        resultado = CalculoFactoresService().calcular(
            montos, calculables=set(montos), obligatorios=FACTORES_BASE
        )
        self.stdout.write(json.dumps({
            "ejemplo": "Datos ficticios; reglas de cálculo declaradas explícitamente",
            "base_calculo": str(resultado.base_calculo),
            "factores": {str(numero): format(valor, ".8f") for numero, valor in resultado.factores.items()},
            "suma_f8_f19": format(resultado.suma_f8_f19, ".8f"),
            "politica": "ROUND_HALF_UP, 8 decimales, suma <= 1 estricta; provisional",
        }, ensure_ascii=False, sort_keys=True))
