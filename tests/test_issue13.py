"""Pruebas del issue #13: aria en formularios genéricos y cabeceras de seguridad.

Son SimpleTestCase, como el resto de tests/: no usan Oracle ni MongoDB.
El equipo decidió no registrar los accesos denegados, así que no hay prueba de eso.
"""
from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.urls import reverse

from calificaciones.forms import FiltrosForm


class FormularioGenericoAccesibleTests(SimpleTestCase):
    """calificaciones/_field.html se usa en filtros de consulta, auditoría y ajustes."""

    def campo(self, datos, nombre):
        form = FiltrosForm(datos)
        form.is_valid()
        return render_to_string("calificaciones/_field.html", {"field": form[nombre]})

    def test_campo_con_error_queda_vinculado_a_su_mensaje(self):
        html = self.campo({"ejercicio": "12"}, "ejercicio")  # menos de 1000: inválido
        self.assertIn('aria-invalid="true"', html)
        self.assertIn('aria-describedby="id_ejercicio_error"', html)
        self.assertIn("mayor o igual a 1000", html)

    def test_id_del_error_no_se_repite(self):
        # Django 5.2 ya pone id="id_<campo>_error" en la lista de errores.
        # Si la plantilla repite ese id en el div que la envuelve, el HTML queda inválido.
        html = self.campo({"ejercicio": "12"}, "ejercicio")
        self.assertEqual(html.count('id="id_ejercicio_error"'), 1)

    def test_campo_sin_error_no_se_marca_invalido(self):
        html = self.campo({"ejercicio": "2026"}, "ejercicio")
        self.assertNotIn('aria-invalid="true"', html)

    def test_filtro_conserva_entrada_numerica_estricta_del_pr19(self):
        # PR #19 usa texto con teclado numérico para rechazar signos y exponentes.
        html = self.campo({"ejercicio": "2026"}, "ejercicio")
        self.assertIn('type="text"', html)
        self.assertIn('inputmode="numeric"', html)
        self.assertIn('pattern="[0-9]{4}"', html)


class CabecerasDeSeguridadTests(SimpleTestCase):
    def test_respuesta_incluye_csp_y_referrer_policy(self):
        response = self.client.get(reverse("cuentas:ingresar"))
        self.assertEqual(response.headers["Referrer-Policy"], "same-origin")
        csp = response.headers["Content-Security-Policy"]
        for directiva in ("default-src 'self'", "script-src 'self'", "style-src 'self'",
                          "frame-ancestors 'none'", "object-src 'none'"):
            self.assertIn(directiva, csp)
        self.assertNotIn("unsafe-inline", csp)

    def test_pagina_500_no_tiene_estilos_en_linea(self):
        # Con style-src 'self', un bloque <style> en la plantilla se ignoraría.
        html = render_to_string("500.html")
        self.assertNotIn("<style", html)

