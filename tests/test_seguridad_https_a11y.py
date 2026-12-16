"""Pruebas del issue #13: HTTPS opcional, accesibilidad y permiso de ajustar.

Son SimpleTestCase, como el resto de tests/: no usan Oracle ni MongoDB.
"""
import os
import runpy
from pathlib import Path
from unittest import mock

from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.core.handlers.exception import convert_exception_to_response
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from calificaciones.adjust_views import ajustar
from calificaciones.forms import IngresoManualForm
from cuentas.models import Corredor, Usuario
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


HTTPS = dict(
    SECURE_SSL_REDIRECT=True, SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
    SECURE_HSTS_SECONDS=31536000, SECURE_HSTS_INCLUDE_SUBDOMAINS=True,
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    SECURE_REDIRECT_EXEMPT=[r"^health/live/$"],
)


class HttpsOpcionalTests(SimpleTestCase):
    def ajustes(self, valor=None):
        """Ejecuta config/settings.py con NUAM_HTTPS=valor (None: variable ausente)."""
        ruta = Path(__file__).resolve().parent.parent / "config" / "settings.py"
        with mock.patch.dict(os.environ):
            os.environ.pop("NUAM_HTTPS", None)
            if valor is not None:
                os.environ["NUAM_HTTPS"] = valor
            return runpy.run_path(str(ruta))

    def test_por_defecto_no_exige_https(self):
        ajustes = self.ajustes()
        self.assertFalse(ajustes["NUAM_HTTPS"])
        self.assertNotIn("SECURE_SSL_REDIRECT", ajustes)
        self.assertNotIn("SESSION_COOKIE_SECURE", ajustes)

    def test_nuam_https_true_activa_los_ajustes(self):
        ajustes = self.ajustes("True")
        for nombre, valor in HTTPS.items():
            self.assertEqual(ajustes[nombre], valor, nombre)

    @override_settings(**HTTPS)
    def test_http_redirige_y_health_live_queda_exento(self):
        respuesta = self.client.get(reverse("cuentas:ingresar"))
        self.assertEqual(respuesta.status_code, 301)
        self.assertTrue(respuesta["Location"].startswith("https://"))
        self.assertEqual(self.client.get(reverse("health-live")).status_code, 200)

    @override_settings(**HTTPS)
    def test_tras_el_proxy_envia_hsts_y_cookies_secure(self):
        respuesta = self.client.get(reverse("cuentas:ingresar"), HTTP_X_FORWARDED_PROTO="https")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Strict-Transport-Security"], "max-age=31536000; includeSubDomains")
        self.assertTrue(respuesta.cookies["csrftoken"]["secure"])


class MensajesAccesiblesTests(SimpleTestCase):
    def test_error_usa_alert_y_los_demas_status(self):
        mensajes = [Message(constants.ERROR, "No se pudo guardar"), Message(constants.SUCCESS, "Guardado"),
                    Message(constants.WARNING, "Revisa el corredor")]
        html = render_to_string("cuentas/base.html", {"messages": mensajes})
        self.assertIn('<span role="alert">No se pudo guardar</span>', html)
        self.assertIn('<span role="status">Guardado</span>', html)
        self.assertIn('<span role="status">Revisa el corredor</span>', html)
        self.assertEqual(html.count('role="alert"'), 1)
        self.assertNotIn('<ul class="messages" role=', html)  # la lista conserva su semántica


class PermisoAjustarTests(SimpleTestCase):
    """ajustar exige INGRESAR (vista previa de ingreso) o MODIFICAR (modificación)."""

    def assert_403(self, rol, pk=None):
        url = reverse("calificaciones:ajustar-ingreso") if pk is None else \
            reverse("calificaciones:ajustar-modificacion", args=[pk])
        request = RequestFactory().post(url, {"token": "ficticio"})
        request.user = Usuario(pk=5, username="ficticio", rol=rol, corredor_id=7)
        request.user._state.fields_cache["corredor"] = Corredor(pk=7, nombre="Corredor ficticio")
        request.session = {"corredor_id": 7}
        with mock.patch("calificaciones.adjust_views.services.leer_previa") as previa, \
                mock.patch("calificaciones.adjust_views.changes._leer") as leer:
            vista = convert_exception_to_response(lambda r: ajustar(r) if pk is None else ajustar(r, pk=pk))
            self.assertEqual(vista(request).status_code, 403)
        # El rechazo ocurre antes de abrir el token firmado.
        previa.assert_not_called()
        leer.assert_not_called()

    def test_rol_sin_permiso_recibe_403(self):
        self.assert_403(Usuario.Rol.REVISION)  # REVISION no ingresa
        self.assert_403(Usuario.Rol.OPERADOR, pk=1)  # OPERADOR no modifica
