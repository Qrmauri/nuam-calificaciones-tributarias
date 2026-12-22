"""Apoyo de pruebas: sesiones simuladas que también quedan ligadas al navegador.

`force_login` crea la sesión sin una respuesta HTTP, así que el cliente no recibe
la cookie del navegador. Aquí se le entrega, como haría un ingreso real. Los
ingresos por formulario no pasan por este módulo: usan la cookie de la respuesta.
"""
from unittest.mock import patch

from django.test import Client
from django.test.runner import DiscoverRunner

from cuentas.control_acceso import COOKIE_NAVEGADOR, ligar

_cookies_originales = Client._set_login_cookies


def _cookies_con_navegador(client, request):
    _cookies_originales(client, request)
    client.cookies[COOKIE_NAVEGADOR] = request.secreto_navegador


def ligar_cliente(client, session):
    """Para sesiones armadas a mano. Quien llama guarda la sesión."""
    client.cookies[COOKIE_NAVEGADOR] = ligar(session, client.defaults.get("HTTP_USER_AGENT", ""))


class Ejecutor(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        self._parche = patch.object(Client, "_set_login_cookies", _cookies_con_navegador)
        self._parche.start()

    def teardown_test_environment(self, **kwargs):
        self._parche.stop()
        super().teardown_test_environment(**kwargs)
