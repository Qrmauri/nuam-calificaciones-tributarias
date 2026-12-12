from decimal import Decimal
from html.parser import HTMLParser

from django.test import SimpleTestCase
from django.template.loader import render_to_string

from calificaciones.forms import IngresoManualForm
from calificaciones.templatetags.decimales import factor8
from catalogo.factores import ACTIVOS, PENDIENTES


def datos_ingreso(modo="MONTOS", **cambios):
    data = {
        "modo": modo, "mercado": "ACC", "ejercicio": "2026", "instrumento": "PRUEBA-FICTICIA",
        "fecha_pago": "2026-12-01", "valor_historico": "100", "descripcion": "Ejemplo ficticio para pruebas",
        **{f"f{n}": "0" for n in range(8, 34)},
    }
    data.update({"f8": "60", "f9": "40", "f25": "20"} if modo == "MONTOS" else {"f8": "0.6", "f9": "0.4", "f25": "0.2"})
    return {**data, **cambios}


class IngresoManualTests(SimpleTestCase):
    def test_widget_names_ids_and_successful_values_preserve_post_contract(self):
        class Fields(HTMLParser):
            def __init__(self):
                super().__init__(); self.inputs = {}; self.select = None; self.options = []
            def handle_starttag(self, tag, attrs):
                data = dict(attrs)
                if tag == 'input' and data.get('name') and 'disabled' not in data:
                    if data.get('type') != 'checkbox' or 'checked' in data:
                        self.inputs[data['name']] = (data.get('id'), data.get('value', 'on' if data.get('type') == 'checkbox' else ''))
                elif tag == 'select' and 'disabled' not in data:
                    self.select = data; self.options = []
                elif tag == 'option' and self.select:
                    self.options.append(data)
            def handle_endtag(self, tag):
                if tag == 'select' and self.select:
                    selected = next((x for x in self.options if 'selected' in x), self.options[0])
                    self.inputs[self.select['name']] = (self.select.get('id'), selected.get('value', ''))
                    self.select = None
        for modo in ('MONTOS', 'FACTORES'):
            form = IngresoManualForm(datos_ingreso(modo, numero_dividendo='3', factor_actualizacion='1.00000000', acogido_isfut='on'))
            self.assertTrue(form.is_valid(), form.errors)
            old = Fields(); new = Fields()
            old.feed(f'<input type="hidden" name="modo" value="{modo}">')
            old.feed(''.join(str(field) for field in form.identificacion + form.valores if field.name != 'modo'))
            new.feed(render_to_string('calificaciones/nuevo.html', {'form': form}))
            for extra in ('csrfmiddlewaretoken',): new.inputs.pop(extra, None)
            self.assertEqual(new.inputs, old.inputs)

    def test_oracle_zero_and_small_factors_display_eight_decimal_places(self):
        self.assertEqual(factor8(Decimal("0E-8")), "0.00000000")
        self.assertEqual(factor8(Decimal("1E-8")), "0.00000001")
        self.assertEqual(factor8(Decimal(1)), "1.00000000")

    def test_rendered_mode_is_a_value_instead_of_a_nested_select(self):
        for modo in ("MONTOS", "FACTORES"):
            page = render_to_string("calificaciones/nuevo.html", {"form": IngresoManualForm(modo=modo)})
            self.assertIn(f'name="modo" value="{modo}"', page)
            self.assertNotIn('value="<select', page)

    def test_manual_ui_keeps_every_factor_once_and_pending_fields_unavailable(self):
        for modo, button in (("MONTOS", "Calcular y revisar"), ("FACTORES", "Revisar factores")):
            page = render_to_string("calificaciones/nuevo.html", {"form": IngresoManualForm(modo=modo)})
            for n in range(8, 34):
                self.assertEqual(page.count(f'name="f{n}"'), 1)
            for n in range(34, 38):
                self.assertNotIn(f'name="f{n}"', page)
            self.assertIn(button, page)
            self.assertIn('id="factores-base"', page)
            self.assertIn('id="factores-adicionales"', page)
            self.assertIn('type="button" class="secondary" id="fill-zeros"', page)
            self.assertIn('type="text"', page)
            self.assertIn('Desde 2017 (F20–F28)', page)
            self.assertIn('Hasta 2016 (F29–F33)', page)
            self.assertEqual(page.count('data-preview='), 0 if modo == 'FACTORES' else 26)

    def test_optional_fields_remain_available_and_errors_open_the_section(self):
        for form in (IngresoManualForm(), IngresoManualForm(datos_ingreso(factor_actualizacion="ABC"))):
            page = render_to_string("calificaciones/nuevo.html", {"form": form})
            self.assertEqual(page.count('name="factor_actualizacion"'), 1)
            self.assertEqual(page.count('name="acogido_isfut"'), 1)
            self.assertEqual(page.count('name="no_inscrito"'), 1)
            self.assertIn('Más datos del pago (opcional)', page)
            if form.is_bound:
                self.assertIn('class="manual-optional" open', page)
                self.assertIn('href="#id_factor_actualizacion"', page)

    def test_error_summary_links_to_invalid_field_and_retains_entered_values(self):
        form = IngresoManualForm(datos_ingreso(f8="-1", instrumento="PAGO-QUE-DEBE-CONSERVARSE"))
        self.assertFalse(form.is_valid())
        page = render_to_string("calificaciones/nuevo.html", {"form": form})
        self.assertIn('id="manual-errors"', page)
        self.assertIn('href="#id_f8"', page)
        self.assertIn('value="PAGO-QUE-DEBE-CONSERVARSE"', page)
        self.assertIn('value="-1"', page)
        self.assertIn('data-bound="true"', page)

    def test_zero_fill_button_is_offered_by_script_and_only_reaches_enabled_values(self):
        page = render_to_string("calificaciones/nuevo.html", {"form": IngresoManualForm(), "pendientes": PENDIENTES})
        self.assertIn('class="manual-fill" hidden', page)
        self.assertIn('id="fill-zeros">Completar vacíos con 0</button>', page)
        self.assertIn('src="/static/js/ingreso-manual.js"', page)
        self.assertNotIn('src="/static/js/ingreso.js"', page)
        valores = page[page.index('<table class="manual-table"'):page.index('</table>')]
        for numero in ACTIVOS:
            self.assertIn(f'name="f{numero}"', valores)
        for numero in PENDIENTES:
            self.assertNotIn(f'name="f{numero}"', page)

    def test_tab_title_matches_the_operation(self):
        page = render_to_string("calificaciones/nuevo.html", {"form": IngresoManualForm()})
        self.assertInHTML("<title>Ingreso manual · nuam</title>", page)
        page = render_to_string("calificaciones/nuevo.html", {"form": IngresoManualForm(), "titulo": "Modificar calificación"})
        self.assertInHTML("<title>Modificar calificación · nuam</title>", page)

    def test_review_summary_uses_labels_without_changing_signed_data(self):
        form = IngresoManualForm(datos_ingreso("FACTORES", acogido_isfut="on", numero_dividendo=""))
        self.assertTrue(form.is_valid(), form.errors)
        firmados = form.datos_serializables()
        resumen = dict(form.resumen)
        for etiqueta, valor in {"Mercado": "Acciones", "Forma de ingreso": "Factores directos", "Fecha de pago": "2026-12-01",
                                "Acogido a ISFUT": "Sí", "Instrumento no inscrito": "No", "Tipo de sociedad": "Sin especificar",
                                "Número de dividendo": "0", "Factor de actualización": "0.00000000"}.items():
            self.assertEqual(resumen[etiqueta], valor)
        self.assertEqual(form.datos_serializables(), firmados)
        self.assertEqual((firmados["mercado"], firmados["modo"], firmados["acogido_isfut"]), ("ACC", "FACTORES", True))
        page = render_to_string("calificaciones/previa.html", {"form": form, "token": "ficticio", "factores": []})
        for codigo in ("ACC", "FACTORES", "True", "False"):
            self.assertNotIn(f"<dd>{codigo}</dd>", page)
        self.assertInHTML("<dd>Factores directos</dd>", page)

    def test_excel_example_uses_only_distribution_amounts_in_denominator(self):
        data = datos_ingreso(f8="192770580", f9="64161878", f11="111812860", f25="71298705", f30="15837333")
        form = IngresoManualForm(data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.resultado.base_calculo, Decimal("368745318"))
        for numero, esperado in {8: "0.52277431", 9: "0.17400052", 11: "0.30322517", 25: "0.19335488", 30: "0.04294924"}.items():
            self.assertEqual(form.resultado.factores[numero], Decimal(esperado))

    def test_serialized_small_decimals_can_be_validated_again(self):
        form = IngresoManualForm(datos_ingreso("FACTORES", f25="0.00000001", f26="0.00000000"))
        self.assertTrue(form.is_valid(), form.errors)
        second = IngresoManualForm(form.datos_serializables())
        self.assertTrue(second.is_valid(), second.errors)
        self.assertEqual(second.resultado.factores[25], Decimal("0.00000001"))

    def test_rejects_missing_values_and_pending_factors(self):
        for cambios in ({"f19": ""}, {"f34": "0"}, {"f37": "0.1"}):
            with self.subTest(cambios=cambios):
                self.assertFalse(IngresoManualForm(datos_ingreso(**cambios)).is_valid())

    def test_rejects_invalid_precision_and_range(self):
        for cambios in ({"f8": "-1"}, {"f8": 0.1}, {"f8": "1e2"}, {"f8": "1,25"},
                        {"f8": "99999999999999999"}, {"f8": "1.001"}, {"descripcion": "x" * 201},
                        {"mercado": "OTR"}, {"valor_historico": "10000000000"}, {"ejercicio": "999"}):
            with self.subTest(cambios=cambios):
                self.assertFalse(IngresoManualForm(datos_ingreso(**cambios)).is_valid())
        for valor in ("1.00000001", "0.123456789", "NaN", "Infinity"):
            self.assertFalse(IngresoManualForm(datos_ingreso("FACTORES", f8=valor)).is_valid())

    def test_leading_zeros_do_not_increase_decimal_coefficient_precision(self):
        for modo, valor in (("MONTOS", "000000000000000000000060.00"), ("FACTORES", "00000000000000000000000.60")):
            form = IngresoManualForm(datos_ingreso(modo, f8=valor, factor_actualizacion="00000000000000001.00000000"))
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.cleaned_data["factor_actualizacion"], Decimal(1))

    def test_total_base_cannot_overflow_storage(self):
        form = IngresoManualForm(datos_ingreso(f8="9999999999999999.99", f9="9999999999999999.99"))
        self.assertFalse(form.is_valid())
        self.assertIn("base total", str(form.errors))

    def test_zero_base_and_rounding_excess_are_blocked(self):
        data = datos_ingreso(**{f"f{n}": "0" for n in range(8, 34)})
        self.assertFalse(IngresoManualForm(data).is_valid())
        data.update({f"f{n}": "1" for n in range(8, 14)})
        form = IngresoManualForm(data)
        self.assertFalse(form.is_valid())
        self.assertIn("1.00000002", str(form.errors))

    def test_optional_metadata_defaults_and_no_amounts_for_direct_factors(self):
        form = IngresoManualForm(datos_ingreso("FACTORES"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["numero_dividendo"], 0)
        self.assertEqual(form.cleaned_data["factor_actualizacion"], Decimal(0))
        self.assertFalse(form.cleaned_data["acogido_isfut"])
        self.assertIsNone(form.resultado.base_calculo)
