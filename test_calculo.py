from decimal import Decimal

from django.test import SimpleTestCase

from calculo.servicio import ErrorCalculo, calcular_factores, validar_factor, validar_factores
from catalogo.models import NUMEROS_FACTOR


def factores_validos(**cambios):
    valores = {n: Decimal(0) for n in NUMEROS_FACTOR if n < 34}
    valores.update({8: Decimal("0.6"), 19: Decimal("0.4")})
    valores.update({int(k[1:]): v for k, v in cambios.items()})
    return valores


EJEMPLO_INFORME = {
    8: Decimal("192770580"),
    9: Decimal("64161878"),
    11: Decimal("111812860"),
    25: Decimal("71298705"),
    30: Decimal("15837333"),
}


class CalculoTests(SimpleTestCase):
    def test_ejemplo_informe_diagnostico(self):
        # Informe de Eval 2, sección 6.2 (base 368.745.318). Cubre HU03 esc. 2.
        base, factores = calcular_factores(EJEMPLO_INFORME)
        self.assertEqual(base, Decimal("368745318"))
        esperados = {8: "0.52277431", 9: "0.17400052", 11: "0.30322517", 25: "0.19335488", 30: "0.04294924"}
        for n, valor in esperados.items():
            self.assertEqual(factores[n], Decimal(valor), f"factor {n}")

    def test_ejemplo_informe_suma_exacta_uno_se_acepta(self):
        # RN02: 0,52277431 + 0,17400052 + 0,30322517 = 1,00000000 (límite permitido).
        _, factores = calcular_factores(EJEMPLO_INFORME)
        valores = factores_validos(f8=factores[8], f9=factores[9], f11=factores[11], f19=Decimal(0))
        self.assertEqual(validar_factores(valores), {})

    def test_factor_es_monto_sobre_base_con_8_decimales(self):
        base, factores = calcular_factores({8: Decimal("1"), 9: Decimal("2")})
        self.assertEqual(base, Decimal("3"))
        self.assertEqual(factores[8], Decimal("0.33333333"))
        self.assertEqual(factores[9], Decimal("0.66666667"))
        self.assertIsNone(factores[10])

    def test_base_cero_se_rechaza(self):
        with self.assertRaisesMessage(ErrorCalculo, "Base de cálculo en cero"):
            calcular_factores({8: Decimal(0), 20: Decimal(5)})

    def test_monto_negativo_se_rechaza(self):
        with self.assertRaises(ErrorCalculo):
            calcular_factores({8: Decimal(-1)})

    def test_no_usa_float(self):
        _, factores = calcular_factores({8: Decimal("368745318"), 9: Decimal("1")})
        self.assertTrue(all(isinstance(v, Decimal) for v in factores.values() if v is not None))


class ValidacionFactoresTests(SimpleTestCase):
    def test_reglas_de_un_factor(self):
        self.assertIsNone(validar_factor(Decimal("0")))
        self.assertIsNone(validar_factor(Decimal("1")))
        self.assertIsNone(validar_factor(Decimal("0.12345678")))
        self.assertIn("negativo", validar_factor(Decimal("-0.1")))
        self.assertIn("mayor que 1", validar_factor(Decimal("1.00000001")))
        self.assertIn("8 decimales", validar_factor(Decimal("0.123456789")))
        self.assertIn("numérico", validar_factor("ABC"))

    def test_suma_exactamente_1_es_valida(self):
        self.assertEqual(validar_factores(factores_validos()), {})

    def test_suma_mayor_que_1_se_rechaza_con_suma_y_limite(self):
        # PF-02 fila 2: 0.60 + 0.40000001 = 1.00000001.
        errores = validar_factores(factores_validos(f19=Decimal("0.40000001")))
        self.assertIn("1.00000001", errores["suma"])
        self.assertIn("máximo permitido es 1", errores["suma"])

    def test_factor_obligatorio_vacio_se_rechaza_y_34_a_37_son_opcionales(self):
        valores = factores_validos()
        valores[20] = None
        errores = validar_factores(valores)
        self.assertEqual(set(errores), {20})
