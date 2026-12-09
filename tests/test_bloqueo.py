from django.test import override_settings
from django.urls import reverse

from cuentas.models import Usuario
from tests.base import ConDatos


@override_settings(LOGIN_MAX_INTENTOS=3, LOGIN_BLOQUEO_MINUTOS=15)
class BloqueoLoginTests(ConDatos):
    def intentar(self, clave):
        return self.client.post(reverse("login"), {"username": "operador_a", "password": clave})

    def test_bloquea_tras_intentos_fallidos_aunque_luego_use_la_clave_correcta(self):
        for _ in range(3):
            self.intentar("mala")
        usuario = Usuario.objects.get(username="operador_a")
        self.assertTrue(usuario.esta_bloqueado())
        respuesta = self.intentar("x")
        self.assertContains(respuesta, "bloqueada temporalmente")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_ingreso_correcto_reinicia_el_contador(self):
        self.intentar("mala")
        self.intentar("x")
        self.assertEqual(Usuario.objects.get(username="operador_a").intentos_fallidos, 0)
