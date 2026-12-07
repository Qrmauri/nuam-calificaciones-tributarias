from copy import deepcopy
from decimal import Decimal, Inexact, ROUND_DOWN, localcontext
from io import StringIO
import json

from django.core.management import call_command
from django.test import SimpleTestCase

from calculo.services import CalculoFactoresService
from calculo.validation import ErrorFactores, FACTORES_BASE


def montos_base():
    valores = {numero: "0" for numero in FACTORES_BASE}
    valores.update({8: "60", 19: "40"})
    return valores


def factores_base():
    valores = {numero: "0" for numero in FACTORES_BASE}
    valores.update({8: "0.60", 19: "0.40"})
    return valores


class CalculoTests(SimpleTestCase):
    def setUp(self):
        self.service = CalculoFactoresService()

    def calcular(self, montos):
        return self.service.calcular(montos, calculables=set(montos), obligatorios=FACTORES_BASE)

    def validar(self, factores):
        return self.service.validar(factores, obligatorios=FACTORES_BASE)

    def assert_codigo(self, codigo, funcion, *args, **kwargs):
        with self.assertRaises(ErrorFactores) as error:
            funcion(*args, **kwargs)
        self.assertEqual(error.exception.codigo, codigo)
        return error.exception

    def test_base_uses_only_f8_to_f19(self):
        valores = montos_base()
        valores[25] = "20"
        resultado = self.calcular(valores)
        self.assertEqual(resultado.base_calculo, Decimal("100"))
        self.assertEqual(resultado.factores[8], Decimal("0.60000000"))
        self.assertEqual(resultado.factores[19], Decimal("0.40000000"))
        self.assertEqual(resultado.factores[25], Decimal("0.20000000"))
        self.assertEqual(resultado.suma_f8_f19, Decimal("1.00000000"))

    def test_calculated_factors_have_exactly_eight_decimals(self):
        resultado = self.calcular(montos_base())
        self.assertTrue(all(value.as_tuple().exponent == -8 for value in resultado.factores.values()))
        self.assertEqual(format(resultado.factores[9], ".8f"), "0.00000000")

    def test_round_half_up_at_exact_tie(self):
        valores = {numero: "0" for numero in FACTORES_BASE}
        valores.update({8: "200000000", 25: "1"})
        self.assertEqual(self.calcular(valores).factores[25], Decimal("0.00000001"))

    def test_just_below_tie_does_not_round_up_due_to_lost_precision(self):
        valores = {numero: "0" for numero in FACTORES_BASE}
        valores.update({8: "200000000", 25: "0." + "9" * 80})
        self.assertEqual(self.calcular(valores).factores[25], Decimal("0.00000000"))

    def test_callers_decimal_context_cannot_change_calculation(self):
        with localcontext() as context:
            context.prec = 2
            context.rounding = ROUND_DOWN
            context.traps[Inexact] = True
            resultado = self.calcular(montos_base())
            self.assertEqual(resultado.factores[8], Decimal("0.60000000"))
            self.assertEqual(context.prec, 2)
            self.assertEqual(context.rounding, ROUND_DOWN)

    def test_zero_base_is_rejected_even_with_positive_non_base_amount(self):
        valores = {numero: "0" for numero in FACTORES_BASE}
        valores[25] = "10"
        self.assert_codigo("base_cero", self.calcular, valores)

    def test_rounding_excess_is_rejected_without_tolerance(self):
        valores = {numero: "0" for numero in FACTORES_BASE}
        valores.update({numero: "1" for numero in range(8, 14)})
        self.assert_codigo("suma_excedida", self.calcular, valores)

    def test_missing_amount_is_not_replaced_with_zero(self):
        valores = montos_base()
        del valores[9]
        error = self.assert_codigo(
            "monto_obligatorio", self.service.calcular, valores,
            calculables=FACTORES_BASE, obligatorios=FACTORES_BASE,
        )
        self.assertEqual(error.factor, 9)

    def test_empty_or_negative_amount_is_rejected(self):
        for valor, codigo in ((None, "monto_obligatorio"), ("", "monto_obligatorio"), ("-1", "numero_negativo")):
            with self.subTest(valor=valor):
                valores = montos_base()
                valores[8] = valor
                self.assert_codigo(codigo, self.calcular, valores)

    def test_amount_producing_factor_above_one_is_rejected_before_rounding(self):
        valores = montos_base()
        valores[25] = "100.000000001"
        self.assert_codigo("factor_fuera_rango", self.calcular, valores)

    def test_extra_amount_without_declared_rule_is_rejected(self):
        valores = montos_base()
        valores[25] = "10"
        self.assert_codigo(
            "monto_sin_regla", self.service.calcular, valores,
            calculables=FACTORES_BASE, obligatorios=FACTORES_BASE,
        )

    def test_configuration_cannot_skip_the_base_or_required_formula(self):
        for calculables, obligatorios in (({8}, {8}), (FACTORES_BASE, FACTORES_BASE | {25})):
            with self.subTest(calculables=calculables):
                self.assert_codigo(
                    "configuracion_incompleta", self.service.calcular, montos_base(),
                    calculables=calculables, obligatorios=obligatorios,
                )

    def test_no_formula_for_undeclared_factors_is_invented(self):
        resultado = self.calcular(montos_base())
        self.assertNotIn(34, resultado.factores)
        self.assertNotIn(37, resultado.factores)

    def test_inputs_and_returned_factors_cannot_be_silently_overwritten(self):
        valores = montos_base()
        original = deepcopy(valores)
        resultado = self.calcular(valores)
        self.assertEqual(valores, original)
        with self.assertRaises(TypeError):
            resultado.factores[8] = Decimal("0")

    def test_float_and_boolean_values_are_rejected(self):
        for valor in (0.5, True, False, object()):
            with self.subTest(tipo=type(valor)):
                valores = montos_base()
                valores[8] = valor
                self.assert_codigo("tipo_invalido", self.calcular, valores)

    def test_non_finite_decimals_are_rejected(self):
        for valor in (Decimal("NaN"), Decimal("sNaN"), Decimal("Infinity"), Decimal("-Infinity")):
            with self.subTest(valor=valor):
                valores = montos_base()
                valores[8] = valor
                self.assert_codigo("numero_no_finito", self.calcular, valores)

    def test_malformed_strings_are_rejected(self):
        for valor in ("1,2", "1_000", "1e2", "abc", "NaN", "１", "=1+1"):
            with self.subTest(valor=valor):
                valores = montos_base()
                valores[8] = valor
                self.assert_codigo("numero_invalido", self.calcular, valores)

    def test_unbounded_numeric_inputs_are_rejected(self):
        for valor in ("9" * 257, Decimal("1e999999"), 10 ** 2000):
            with self.subTest(tipo=type(valor)):
                valores = montos_base()
                valores[8] = valor
                self.assert_codigo("limite_tecnico", self.calcular, valores)

    def test_factor_identifiers_must_be_supported_integers(self):
        for numero in (7, 38, "8", True):
            with self.subTest(numero=numero):
                valores = factores_base()
                valores[numero] = "0"
                self.assert_codigo("factor_desconocido", self.validar, valores)

    def test_non_mapping_input_is_rejected(self):
        self.assert_codigo("entrada_invalida", self.validar, ["0.6", "0.4"])

    def test_direct_factors_accept_exact_sum_one_and_explicit_zero(self):
        resultado = self.validar(factores_base())
        self.assertEqual(resultado.suma_f8_f19, Decimal("1.00000000"))
        self.assertEqual(resultado.factores[9], Decimal("0.00000000"))
        self.assertIsNone(resultado.base_calculo)

    def test_direct_sum_above_one_is_rejected_even_in_low_precision_context(self):
        valores = factores_base()
        valores.update({8: "0.50000001", 19: "0.50000000"})
        with localcontext() as context:
            context.prec = 2
            self.assert_codigo("suma_excedida", self.validar, valores)

    def test_direct_invalid_range_or_precision_is_not_rounded_into_validity(self):
        for valor, codigo in (("-0.1", "numero_negativo"), ("1.00000001", "factor_fuera_rango"), ("0.123456789", "precision_factor"), ("0.500000000", "precision_factor")):
            with self.subTest(valor=valor):
                valores = factores_base()
                valores[8] = valor
                self.assert_codigo(codigo, self.validar, valores)

    def test_missing_or_empty_base_factor_prevents_sum_validation(self):
        valores = factores_base()
        del valores[8]
        self.assert_codigo("suma_incompleta", self.service.validar, valores, obligatorios=set())
        valores[8] = None
        self.assert_codigo("factor_obligatorio", self.service.validar, valores, obligatorios=set())

    def test_optional_empty_is_preserved_and_required_empty_is_rejected(self):
        valores = factores_base()
        valores[34] = ""
        self.assertIsNone(self.validar(valores).factores[34])
        self.assert_codigo(
            "factor_obligatorio", self.service.validar, valores, obligatorios=FACTORES_BASE | {34}
        )

    def test_direct_example_factors_reported_in_the_document(self):
        valores = {numero: "0" for numero in FACTORES_BASE}
        valores.update({8: "0.52277431", 9: "0.17400052", 11: "0.30322517", 25: "0.19335488", 30: "0.04294924"})
        self.assertEqual(self.validar(valores).suma_f8_f19, Decimal("1.00000000"))

    def test_console_demo_runs_without_database_and_serializes_decimals_as_text(self):
        output = StringIO()
        call_command("demostrar_calculo", stdout=output)
        resultado = json.loads(output.getvalue())
        self.assertEqual(resultado["base_calculo"], "100")
        self.assertEqual(resultado["factores"]["25"], "0.20000000")
        self.assertEqual(resultado["suma_f8_f19"], "1.00000000")
