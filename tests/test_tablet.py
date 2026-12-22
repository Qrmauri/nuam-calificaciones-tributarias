import re
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from django.core.paginator import Paginator
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase

from calificaciones.forms import IngresoManualForm
from calificaciones.models import Calificacion
from cargas.models import Carga
from cuentas.models import Usuario

RAIZ = Path(__file__).resolve().parents[1]


class PaginaMixin:
    def pagina(self, plantilla, usuario=None, **contexto):
        request = RequestFactory().get("/")
        request.user = usuario or type("Anonimo", (), {"is_authenticated": False})()
        request.resolver_match = None
        return render_to_string(plantilla, {"request": request, **contexto})


class TabletTests(PaginaMixin, SimpleTestCase):
    def test_menu_plegable_es_un_popover_con_boton_para_abrir_y_cerrar(self):
        html = self.pagina("cuentas/cuenta.html", Usuario(pk=1, username="op", rol="OPERADOR"))
        self.assertRegex(html, r'<aside class="lateral" id="menu-lateral" popover[ >]')
        self.assertEqual(html.count('popovertarget="menu-lateral"'), 2)
        self.assertEqual(html.count('popovertargetaction="hide"'), 1)

    def test_sin_sesion_no_se_ofrece_el_menu(self):
        html = self.pagina("cuentas/totp_verificar.html")
        self.assertNotIn("menu-abrir", html)

    def test_hoja_tablet_se_carga_despues_de_las_demas(self):
        html = self.pagina("cuentas/totp_verificar.html")
        hojas = re.findall(r'href="[^"]*css/([\w-]+)[^"]*\.css"', html)
        self.assertEqual(hojas[-1], "tablet")

    def test_pantallas_de_acceso_usan_el_formato_comodo(self):
        for nombre in ("ingreso", "otp", "totp_verificar", "totp_configurar", "admin_form"):
            texto = (RAIZ / f"cuentas/templates/cuentas/{nombre}.html").read_text(encoding="utf-8")
            self.assertIn("{% block main_class %}pantalla-acceso{% endblock %}", texto, nombre)

    def test_reglas_tactiles_solo_dentro_de_media_queries(self):
        css = (RAIZ / "static/css/tablet.css").read_text(encoding="utf-8")
        fuera = css.split("@media", 1)[0]
        self.assertNotIn("min-height", fuera)
        self.assertIn("min-height: 44px", css)
        self.assertEqual(css.count("{"), css.count("}"))


class TelefonoTests(PaginaMixin, SimpleTestCase):
    """Tarjetas en vertical: el mismo HTML de la tabla, con etiquetas y semántica explícita."""

    def calificaciones(self, completa=False):
        item = Calificacion(pk=7, instrumento="TEL-01", fecha_pago=date(2026, 11, 12), ejercicio=2026, mercado="ACC",
                            descripcion="Dividendo ficticio", secuencia=1, origen="CORREDOR", canal_ingreso="ARCHIVO",
                            factor_actualizacion=0, suma_f8_f19=1)
        factor = SimpleNamespace(factor=SimpleNamespace(valor="0.6"))
        return self.pagina("calificaciones/listado.html", Usuario(pk=1, username="op", rol="OPERADOR"), form=[],
                           pagina=Paginator([item], 10).page(1), catalogo=[(8, "Concepto")], filas=[(item, [factor] if completa else [])],
                           completa=completa, otra_vista="" if completa else "vista=completa")

    def cargas(self):
        carga = Carga(pk=uuid4(), nombre_archivo="ficticio.csv", creada_en=datetime(2026, 12, 22, 8, 0),
                      usuario=Usuario(username="op"), tipo="FACTORES", estado="LISTA", total_leidas=1, total_validas=1,
                      total_creadas=0, total_actualizadas=0, total_rechazadas=0)
        return self.pagina("cargas/listado.html", Usuario(pk=1, username="op", rol="OPERADOR"),
                           pagina=Paginator([carga], 10).page(1))

    def tabla(self, html):
        return re.search(r'<div class="table-scroll tarjetas".*?</table>', html, re.S).group()

    def test_las_tarjetas_conservan_la_semantica_de_tabla(self):
        for html in (self.calificaciones(), self.calificaciones(completa=True), self.cargas()):
            tabla = self.tabla(html)
            for etiqueta, rol in (("table", "table"), ("thead", "rowgroup"), ("tbody", "rowgroup"), ("tr", "row"), ("td", "cell")):
                abiertas = re.findall(rf"<{etiqueta}[ >][^>]*>?", tabla)
                self.assertTrue(abiertas)
                self.assertTrue(all(f'role="{rol}"' in marca for marca in abiertas), etiqueta)
            for marca in re.findall(r"<th [^>]*>", tabla):
                self.assertIn('role="columnheader"' if 'scope="col"' in marca else 'role="rowheader"', marca)

    def test_cada_celda_visible_tiene_la_etiqueta_de_su_encabezado(self):
        calificacion = ["Fecha de pago", "Descripción", "Origen"]  # igual en la vista resumida y en la completa
        esperadas = (calificacion, calificacion,
                     ["Fecha", "Estado", "Leídas", "Creadas", "Actualizadas", "Rechazadas", "Pendientes de cierre"])
        for html, visibles in zip((self.calificaciones(), self.calificaciones(completa=True), self.cargas()), esperadas):
            tabla = self.tabla(html)
            encabezados = re.findall(r'<th scope="col" role="columnheader"([^>]*)>(.*?)</th>', tabla)
            celdas = re.findall(r'<td role="cell"([^>]*)>', tabla)
            self.assertEqual(len(encabezados), len(celdas) + 1)  # la primera columna es el encabezado de fila
            for (atributos, texto), celda in zip(encabezados[1:], celdas):
                # Se ocultan juntos, para que el lector no asocie la celda a otro encabezado.
                self.assertEqual("en-detalle" in atributos, "en-detalle" in celda, texto)
                if "en-detalle" not in celda:
                    self.assertIn(f'data-etiqueta="{texto}"', celda)
            self.assertEqual(re.findall(r'data-etiqueta="([^"]+)"', tabla), visibles)

    def test_se_avisa_donde_estan_los_datos_que_no_muestra_la_tarjeta(self):
        self.assertIn("Los factores y los demás datos están en el detalle", self.calificaciones())
        self.assertIn('href="/calificaciones/7/"', self.calificaciones())
        self.assertIn("El contenido y las filas están en el detalle", self.cargas())

    def test_en_tarjetas_no_se_ofrece_cambiar_entre_vistas_que_se_ven_igual(self):
        for completa, texto in ((False, "Ver todos los factores"), (True, "Ver tabla resumida")):
            html = self.calificaciones(completa)
            self.assertRegex(html, rf'<p class="sin-tarjetas"><a class="button secondary"[^>]*>{texto}</a></p>')
            self.assertEqual(html.count('<p class="con-tarjetas">'), 1)

    def test_los_formularios_largos_recomiendan_otra_pantalla_sin_bloquear(self):
        usuario = Usuario(pk=1, username="op", rol="OPERADOR")
        for plantilla, contexto in (("calificaciones/nuevo.html", {"form": IngresoManualForm()}), ("cargas/nueva.html", {"form": []})):
            html = self.pagina(plantilla, usuario, **contexto)
            self.assertEqual(html.count("aviso-telefono"), 1, plantilla)
            self.assertIn('type="submit"', html)

    def test_lo_propio_del_telefono_no_alcanza_tablet_ni_escritorio(self):
        css = (RAIZ / "static/css/tablet.css").read_text(encoding="utf-8").split("TELÉFONO", 1)[1].split("*/", 1)[1]
        fuera = css.split("@media", 1)[0].strip()
        self.assertEqual(fuera, ".con-tarjetas, .aviso-telefono { display: none; }")
        vertical = "(max-width: 600px)"
        horizontal = "(max-width: 950px) and (max-height: 500px) and (orientation: landscape) and (pointer: coarse)"
        consultas = [consulta.strip() for consulta in re.findall(r"@media ([^{]+){", css)]
        self.assertEqual(consultas, [vertical, horizontal, f"{vertical}, {horizontal}"])

    def test_plantillas_sin_estilos_ni_scripts_en_linea(self):
        for html in (self.calificaciones(), self.cargas()):
            self.assertNotRegex(html, r"<style|\sstyle=|\son[a-z]+=")
