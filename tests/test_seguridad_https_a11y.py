"""Pruebas del issue #13: HTTPS opcional, accesibilidad y permiso de ajustar.

Son SimpleTestCase, como el resto de tests/: no usan Oracle ni MongoDB.
"""
from django.template.loader import render_to_string
from django.test import SimpleTestCase

from calificaciones.forms import IngresoManualForm
from tests.test_ingreso_manual import datos_ingreso


class IngresoManualIdUnicoTests(SimpleTestCase):
    """_manual_field.html y _manual_table_row.html: el JS busca «<id>_error» por id."""

    def test_id_del_error_aparece_una_vez_en_el_ingreso_manual(self):
        form = IngresoManualForm(datos_ingreso(ejercicio="12", f8="-1"))
        self.assertFalse(form.is_valid())
        html = render_to_string("calificaciones/nuevo.html", {"form": form})
        for campo in ("id_ejercicio", "id_f8"):  # identificación y fila de factores
            self.assertEqual(html.count(f'id="{campo}_error"'), 1)
            self.assertIn(f'aria-describedby="{campo}_error', html)
