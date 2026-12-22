"""Tabla Antes/Después de "Revisar modificación", sin SQL: el registro actual es un objeto simulado."""
from decimal import Decimal
from types import SimpleNamespace

from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase

from calificaciones.diferencias import diferencias_modificacion
from calificaciones.forms import IngresoManualForm
from catalogo.factores import CATALOGO
from tests.test_ingreso_manual import datos_ingreso


def formulario(modo="MONTOS", **cambios):
    form = IngresoManualForm(datos_ingreso(modo, **cambios))
    assert form.is_valid(), form.errors
    return form


def registro_actual(modo="MONTOS"):
    """Registro guardado igual a datos_ingreso(modo), con los formatos que devuelve Oracle."""
    form = formulario(modo)
    factores = [SimpleNamespace(numero=n, valor=Decimal(format(form.resultado.factores[n], ".8f")),
                                monto=Decimal(format(form.cleaned_data[f"f{n}"], ".2f")) if modo == "MONTOS" else None)
                for n in range(8, 34)]
    return SimpleNamespace(
        pk=7, instrumento="PRUEBA-FICTICIA", metodo_ingreso=modo, valor_historico=100,
        descripcion="Ejemplo ficticio para pruebas", numero_dividendo=0,
        factor_actualizacion=Decimal("0E-8"), acogido_isfut=False, no_inscrito=False, tipo_sociedad=None,
        base_calculo=Decimal("100.00") if modo == "MONTOS" else None,
        factores=SimpleNamespace(all=lambda: factores))


class DiferenciasModificacionTests(SimpleTestCase):
    def filas(self, item, form):
        return diferencias_modificacion(item, form, CATALOGO)

    def pagina(self, item, form):
        request = RequestFactory().get("/")
        request.user = type("Anonimo", (), {"is_authenticated": False})()
        request.resolver_match = None
        return render_to_string("calificaciones/previa_cambio.html", {
            "request": request, "item": item, "form": form, "token": "t", "factores": [],
            "diferencias": self.filas(item, form)})

    def test_sin_cambios_muestra_mensaje(self):
        for modo in ("MONTOS", "FACTORES"):
            item, form = registro_actual(modo), formulario(modo)
            self.assertEqual(self.filas(item, form), [])
            html = self.pagina(item, form)
            self.assertIn("No hay diferencias con el registro actual.", html)
            self.assertNotIn("Cambios respecto del registro actual", html)

    def test_cambio_de_texto(self):
        filas = self.filas(registro_actual(), formulario(descripcion="Nueva descripción"))
        self.assertEqual([(f["campo"], f["antes"], f["despues"]) for f in filas],
                         [("Descripción", "Ejemplo ficticio para pruebas", "Nueva descripción")])

    def test_cambio_de_factor_se_muestra_con_ocho_decimales_y_nombre_entendible(self):
        item, form = registro_actual("FACTORES"), formulario("FACTORES", f8="0.5", f9="0.5")
        self.assertEqual([f["campo"] for f in self.filas(item, form)],
                         [f"Factor F8 · {CATALOGO[0][1]}", f"Factor F9 · {CATALOGO[1][1]}"])
        html = self.pagina(item, form)
        self.assertIn("Cambios respecto del registro actual", html)
        self.assertIn("<td>0.60000000</td><td>0.50000000</td>", html)
        self.assertNotIn("No hay diferencias", html)

    def test_cambio_de_monto_muestra_monto_y_factor(self):
        filas = self.filas(registro_actual(), formulario(f8="40", f9="60"))
        campos = [f["campo"] for f in filas]
        self.assertIn(f"Monto F8 · {CATALOGO[0][1]}", campos)
        self.assertIn(f"Factor F8 · {CATALOGO[0][1]}", campos)
        self.assertNotIn("Base de cálculo", campos)

    def test_mismo_numero_con_distinto_formato_no_es_cambio(self):
        item = registro_actual()
        item.factor_actualizacion = Decimal("1.00000000")
        form = formulario(factor_actualizacion="1", valor_historico="0100", f8="60.0", f9="40.00")
        self.assertEqual(self.filas(item, form), [])

    def test_cambio_de_forma_de_ingreso_usa_palabras_y_no_codigos(self):
        filas = self.filas(registro_actual("MONTOS"), formulario("FACTORES"))
        resumen = {f["campo"]: (f["antes"], f["despues"]) for f in filas}
        self.assertEqual(resumen["Forma de ingreso"], ("Montos", "Factores directos"))
        self.assertEqual(resumen["Base de cálculo"], (Decimal("100.00"), "No aplica"))
        self.assertFalse(any(campo.startswith("Monto F") for campo in resumen))
        html = self.pagina(registro_actual("MONTOS"), formulario("FACTORES"))
        for codigo in ("MONTOS", "FACTORES", "metodo_ingreso", "base_calculo"):
            self.assertNotIn(f"<td>{codigo}</td>", html)
            self.assertNotIn(f">{codigo}</th>", html)

    def test_texto_con_html_se_muestra_como_texto(self):
        item, form = registro_actual(), formulario(descripcion="Pago O'Connor <script>QA</script>")
        html = self.pagina(item, form)
        self.assertIn("&lt;script&gt;QA&lt;/script&gt;", html)
        self.assertNotIn("<script>QA</script>", html)

    def test_pagina_conserva_titulo_botones_tabla_y_rotula_descripcion(self):
        html = self.pagina(registro_actual(), formulario())
        for texto in ("Revisar modificación", "Factores que se confirmarán", "Confirmar modificación",
                      "Volver a abrir el formulario", "<strong>Descripción:</strong> Ejemplo ficticio para pruebas"):
            self.assertIn(texto, html)
        self.assertNotIn("style=", html)

    def test_la_funcion_no_modifica_el_formulario_ni_el_registro(self):
        item, form = registro_actual(), formulario(descripcion="Otra")
        antes = (dict(form.cleaned_data), vars(item).copy())
        self.filas(item, form)
        self.assertEqual((dict(form.cleaned_data), vars(item).copy()), antes)
