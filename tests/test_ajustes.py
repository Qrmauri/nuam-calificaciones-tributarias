from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from calificaciones.forms import FactoresFinalesForm, IngresoManualForm, con_ajustes
from cargas.csv_format import validar_fila
from tests.test_csv_format import fila_csv
from tests.test_ingreso_manual import datos_ingreso


class AjustesTests(SimpleTestCase):
    def original(self):
        form = IngresoManualForm(datos_ingreso())
        self.assertTrue(form.is_valid(), form.errors)
        return form

    def test_adjusted_factors_keep_base_and_amounts_but_identify_manual_changes(self):
        form = self.original()
        values = {f"f{n}": format(form.resultado.factores[n], "f") for n in range(8, 34)}
        updated = con_ajustes(form, FactoresFinalesForm({**values, "f8": "0.5", "f9": "0.5"}))
        self.assertEqual(updated.resultado.base_calculo, Decimal(100))
        self.assertEqual(updated.cleaned_data["f8"], Decimal(60))
        self.assertEqual(updated.resultado.factores[8], Decimal("0.5"))
        self.assertEqual(updated.ajustados, {8, 9})
        again = IngresoManualForm(updated.datos_serializables())
        self.assertTrue(again.is_valid(), again.errors)
        self.assertEqual(again.ajustados, {8, 9})

    def test_excess_sum_or_pending_factor_cannot_be_saved_as_adjustment(self):
        form = self.original()
        values = {f"f{n}": format(form.resultado.factores[n], "f") for n in range(8, 34)}
        for extra in ({"f8": "1", "f9": "1"}, {"f34": "0"}):
            with self.assertRaises(ValidationError):
                con_ajustes(form, FactoresFinalesForm({**values, **extra}))

    def test_recalculation_requires_explicit_discard_and_removes_previous_overrides(self):
        original = self.original()
        values = {f"f{n}": format(original.resultado.factores[n], "f") for n in range(8, 34)}
        adjusted = con_ajustes(original, FactoresFinalesForm({**values, "f8": "0.5", "f9": "0.5"}))
        recalculated = IngresoManualForm({**adjusted.datos_serializables(), "confirmar_recalculo": True})
        self.assertTrue(recalculated.is_valid(), recalculated.errors)
        self.assertEqual(recalculated.resultado.factores[8], Decimal("0.6"))
        self.assertFalse(recalculated.ajustados)

    def test_csv_serialization_does_not_add_manual_options_to_existing_report_contract(self):
        clean, errors = validar_fila(fila_csv(), "FACTORES")
        self.assertFalse(errors)
        self.assertTrue(set(clean["datos"]).isdisjoint({"no_inscrito", "tipo_sociedad", "aplicar_ajustes", "confirmar_recalculo"}))
