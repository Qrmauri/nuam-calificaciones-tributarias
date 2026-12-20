import re
from pathlib import Path

from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase

from cuentas.models import Usuario

RAIZ = Path(__file__).resolve().parents[1]


class TabletTests(SimpleTestCase):
    def pagina(self, plantilla, usuario=None, **contexto):
        request = RequestFactory().get("/")
        request.user = usuario or type("Anonimo", (), {"is_authenticated": False})()
        request.resolver_match = None
        return render_to_string(plantilla, {"request": request, **contexto})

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
