from datetime import date
from decimal import Decimal

from django.test import TestCase

from calificaciones.models import Calificacion, CalificacionValor, MetodoIngreso, Origen
from calificaciones.services import Valores
from catalogo.models import NUMEROS_FACTOR
from cuentas.models import Corredor, Usuario


def factores_validos(**cambios):
    valores = {n: Decimal(0) for n in NUMEROS_FACTOR if n < 34}
    valores.update({8: Decimal("0.6"), 19: Decimal("0.4")})
    valores.update({int(k[1:]): v for k, v in cambios.items()})
    return valores


DATOS = {
    "ejercicio": 2026,
    "mercado": "ACC",
    "instrumento": "SIM-A",
    "fecha_pago": date(2026, 11, 12),
    "numero_dividendo": 0,
    "descripcion": "Dividendo de prueba",
    "tipo_sociedad": "A",
    "valor_historico": 100,
    "acogido_isfut": False,
    "no_inscrito": False,
    "factor_actualizacion": Decimal(0),
}


class ConDatos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.corredor_a = Corredor.objects.create(rut="1-9", razon_social="A")
        cls.corredor_b = Corredor.objects.create(rut="2-7", razon_social="B")
        crear = Usuario.objects.create_user
        cls.operador_a = crear("operador_a", password="x", rol="OPERADOR", corredor=cls.corredor_a)
        cls.revision_a = crear("revision_a", password="x", rol="REVISION", corredor=cls.corredor_a)
        cls.operador_b = crear("operador_b", password="x", rol="OPERADOR", corredor=cls.corredor_b)
        cls.revision_b = crear("revision_b", password="x", rol="REVISION", corredor=cls.corredor_b)
        cls.auditor = crear("auditor", password="x", rol="ADMIN")
        cls.bolsa = Calificacion.objects.create(
            origen=Origen.SISTEMA, metodo_ingreso=MetodoIngreso.FACTORES, secuencia=1,
            **{k: v for k, v in DATOS.items() if k != "instrumento"}, instrumento="BOLSA-1",
        )
        CalificacionValor.objects.bulk_create(
            CalificacionValor(calificacion=cls.bolsa, factor_id=n, valor=v)
            for n, v in factores_validos().items()
        )

    def valores(self, **cambios):
        return Valores(factores=factores_validos(**cambios))
