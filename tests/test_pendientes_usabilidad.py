import copy
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

from django.http import QueryDict
from django.core.paginator import Paginator
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase

from calificaciones.forms import FiltrosForm, IngresoManualForm
from calificaciones.historial import filas_historial
from calificaciones.models import Calificacion
from catalogo.factores import CATALOGO


def snapshot(**cambios):
    campos = {"ejercicio": 2026, "mercado": "ACC", "instrumento": "PRUEBA-FICTICIA", "fecha_pago": "2026-12-01",
              "valor_historico": 100, "descripcion": "Dividendo", "numero_dividendo": 0,
              "factor_actualizacion": "1", "acogido_isfut": False, "tipo_sociedad": None, "no_inscrito": False}
    base = {"id": 5, "corredor_id": 1, "secuencia": 10001, "origen": "CORREDOR", "estado": "VIGENTE",
            "metodo": "FACTORES", "factores_editados": False, "canal": "MANUAL", "version": 1,
            "version_reglas": "desarrollo-1", "carga_id": None, "campos": campos, "base_calculo": None,
            "suma_f8_f19": "1.00000000", "factores": {"8": "0.60000000", "9": "0.40000000"}, "montos": {}}
    campos.update(cambios.pop("campos", {}))
    return {**base, **cambios}


def pagina(plantilla, **contexto):
    request = RequestFactory().get("/")
    request.user = type("Anonimo", (), {"is_authenticated": False})()
    request.resolver_match = None
    return render_to_string(plantilla, {"request": request, **contexto})


class HistorialTests(SimpleTestCase):
    def filas(self, antes, despues):
        return {f["campo"]: (f["antes"], f["despues"]) for f in filas_historial(antes, despues, CATALOGO)}

    def test_modificacion_muestra_solo_lo_que_cambio_con_rotulos(self):
        despues = snapshot(version=2, metodo="MONTOS", campos={"descripcion": "Otro", "acogido_isfut": True, "mercado": "CFI"},
                           factores={"8": "0.50000000", "9": "0.40000000"})
        self.assertEqual(self.filas(snapshot(), despues), {
            "Forma de ingreso": ("Factores directos", "Montos"), "Versión del registro": ("1", "2"),
            "Mercado": ("Acciones", "Cuotas de fondos de inversión"), "Descripción": ("Dividendo", "Otro"),
            "Acogido a ISFUT": ("No", "Sí"),
            f"Factor F8 · {CATALOGO[0][1]}": ("0.60000000", "0.50000000")})

    def test_mismo_numero_con_otro_formato_no_es_cambio(self):
        self.assertEqual(self.filas(snapshot(), snapshot(campos={"factor_actualizacion": "1.00000000"})), {})

    def test_alta_muestra_los_datos_sin_vacios_ni_nombres_internos(self):
        filas = self.filas({}, snapshot())
        self.assertEqual(filas["Estado"], ("—", "Vigente"))
        self.assertNotIn("Tipo de sociedad", filas)
        self.assertFalse([campo for campo in filas if "_" in campo or campo == "id"])

    def test_monto_que_desaparece_y_valor_no_numerico_no_fallan(self):
        filas = self.filas(snapshot(montos={"8": "60"}), snapshot(campos={"factor_actualizacion": "abc"}))
        self.assertEqual(filas[f"Monto F8 · {CATALOGO[0][1]}"], ("60.00", "—"))
        self.assertEqual(filas["Factor de actualización"], ("1.00000000", "abc"))

    def test_no_modifica_los_registros_guardados(self):
        antes, despues = snapshot(), snapshot(version=2)
        copias = copy.deepcopy((antes, despues))
        filas_historial(antes, despues, CATALOGO)
        self.assertEqual((antes, despues), copias)

    def test_pantalla_sin_json_y_con_el_texto_escapado(self):
        antes, despues = snapshot(), snapshot(campos={"descripcion": "<script>QA</script>"})
        log = SimpleNamespace(antes=antes, despues=despues, get_operacion_display="Modificación manual",
                              fecha=datetime(2026, 12, 22, 9), usuario=SimpleNamespace(username="rev"), cambio_estado="")
        html = pagina("calificaciones/historial.html", item=Calificacion(pk=5, instrumento="X", estado="VIGENTE"),
                      corredor=SimpleNamespace(nombre="A"),
                      eventos=[{"log": log, "filas": filas_historial(antes, despues, CATALOGO)}])
        self.assertIn("&lt;script&gt;QA&lt;/script&gt;", html)
        for texto in ("<script>QA", "<pre", "corredor_id", "factor_actualizacion"):
            self.assertNotIn(texto, html)


class CamposBloqueadosTests(SimpleTestCase):
    def campo(self, nombre, bloqueado):
        form = IngresoManualForm()
        form.fields[nombre].disabled = bloqueado
        return render_to_string("calificaciones/_manual_field.html", {"field": form[nombre]})

    def test_el_rotulo_dice_que_no_es_editable(self):
        html = self.campo("ejercicio", True)
        self.assertIn("(no editable)", html)
        self.assertNotIn("(obligatorio)", html)
        self.assertNotIn("_help", html)

    def test_un_campo_editable_sigue_igual(self):
        html = self.campo("ejercicio", False)
        self.assertNotIn("(no editable)", html)
        self.assertIn("(obligatorio)", html)
        self.assertEqual(html.count("id_ejercicio_help"), 2)


class GrillaTests(SimpleTestCase):
    def grilla(self, completa):
        item = Calificacion(pk=5, instrumento="PRUEBA", fecha_pago=date(2026, 12, 1), ejercicio=2026, mercado="ACC",
                            secuencia=1, factor_actualizacion=Decimal(1), suma_f8_f19=Decimal("0.75"))
        factores = [{"numero": n, "concepto": c, "factor": None} for n, c in CATALOGO] if completa else []
        return pagina("calificaciones/listado.html", form=FiltrosForm(QueryDict("")), catalogo=CATALOGO,
                      pagina=Paginator([item], 20).get_page(1), filas=[(item, factores)], completa=completa,
                      otra_vista="ejercicio=2026" if completa else "ejercicio=2026&vista=completa")

    def test_resumida_tiene_diez_columnas_y_enlaza_la_completa(self):
        html = self.grilla(False)
        self.assertEqual(html.count('<th scope="col"'), 10)
        self.assertIn("0.75000000", html)
        self.assertIn('href="?ejercicio=2026&amp;vista=completa"', html)

    def test_completa_conserva_todos_los_factores_y_la_vista_al_filtrar(self):
        html = self.grilla(True)
        self.assertEqual(html.count('<th scope="col"'), 9 + len(CATALOGO))
        self.assertIn('<input type="hidden" name="vista" value="completa">', html)
        self.assertIn("Ver tabla resumida", html)
