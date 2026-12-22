import re
import secrets
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from cuentas.models import Corredor, Usuario


@override_settings(LOGIN_MAX_INTENTOS=3, LOGIN_BLOQUEO_MINUTOS=15)
class LoginLockTests(TestCase):
    def setUp(self):
        self.password = secrets.token_urlsafe(32)
        self.corredor = Corredor.objects.create(nombre="Corredor login ficticio")
        self.user = Usuario.objects.create_user(username="login_ficticio", password=self.password,
                                               rol="OPERADOR", corredor=self.corredor)

    def intentar(self, password, client=None):
        return (client or self.client).post(reverse("cuentas:ingresar"), {"username": self.user.username, "password": password})

    def test_lock_after_threshold_rejects_correct_password_and_revokes_old_session(self):
        old = Client()
        self.assertEqual(self.intentar(self.password, old).status_code, 302)
        for _ in range(3):
            self.intentar("incorrecta")
        self.user.refresh_from_db()
        self.assertTrue(self.user.esta_bloqueado())
        self.assertEqual(self.user.version_acceso, 2)
        response = self.intentar(self.password)
        self.assertContains(response, "Error de inicio de sesión")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(old.get(reverse("cuentas:cuenta")).status_code, 302)

    def test_success_resets_counter_and_expired_lock_allows_login(self):
        self.intentar("incorrecta")
        self.assertEqual(self.intentar(self.password).status_code, 302)
        self.user.refresh_from_db()
        self.assertEqual(self.user.intentos_fallidos, 0)
        self.client.logout()
        Usuario.objects.filter(pk=self.user.pk).update(bloqueado_hasta=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.intentar(self.password).status_code, 302)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.bloqueado_hasta)
        self.assertEqual(self.client.session["corredor_id"], self.corredor.pk)

    def test_unknown_username_and_inactive_user_do_not_increment_real_account(self):
        self.client.post(reverse("cuentas:ingresar"), {"username": "inexistente", "password": "incorrecta"})
        Usuario.objects.filter(pk=self.user.pk).update(is_active=False)
        self.intentar(self.password)
        self.user.refresh_from_db()
        self.assertEqual(self.user.intentos_fallidos, 0)

    def test_resending_the_same_form_counts_and_other_browser_or_address_does_not_reset(self):
        self.intentar("incorrecta")
        self.intentar("incorrecta")  # Recargar la página de error reenvía exactamente el mismo formulario.
        self.user.refresh_from_db()
        self.assertEqual(self.user.intentos_fallidos, 2)
        otro = Client(HTTP_USER_AGENT="Otro navegador ficticio", REMOTE_ADDR="203.0.113.9")
        self.intentar("incorrecta", otro)
        self.user.refresh_from_db()
        self.assertTrue(self.user.esta_bloqueado())
        for client in (self.client, otro, Client(HTTP_USER_AGENT="Tercero", REMOTE_ADDR="198.51.100.7")):
            self.assertContains(self.intentar(self.password, client), "Error de inicio de sesión")
            self.assertNotIn("_auth_user_id", client.session)

    def test_expired_lock_after_real_threshold_allows_login(self):
        for _ in range(3):
            self.intentar("incorrecta")
        despues = timezone.now() + timedelta(minutes=15, seconds=1)
        with patch("django.utils.timezone.now", return_value=despues):
            self.assertEqual(self.intentar(self.password).status_code, 302)

    def test_notice_is_identical_whether_or_not_the_account_exists_or_is_locked(self):
        aviso = "Tras 3 intentos fallidos, la cuenta se bloquea 15 minutos."

        def pagina(username):
            html = Client().post(reverse("cuentas:ingresar"), {"username": username, "password": "incorrecta"}).content.decode()
            return re.sub(r'name="csrfmiddlewaretoken" value="[^"]+"', "", html.replace(username, "USUARIO"))

        existente = pagina(self.user.username)
        self.assertIn(aviso, existente)
        self.assertEqual(existente, pagina("persona_inexistente"))
        for _ in range(3):
            self.intentar("incorrecta")
        self.assertEqual(existente, pagina(self.user.username))
        self.assertContains(Client().get(reverse("cuentas:ingresar")), aviso)

    def test_lock_is_logged_once_without_username_or_password(self):
        secreto = "clave\ntecleada-ficticia"
        with self.assertLogs("nuam.seguridad", "WARNING") as registro:
            for _ in range(5):
                self.intentar(secreto)
        self.assertEqual(registro.output, [f"WARNING:nuam.seguridad:cuenta_bloqueada usuario_id={self.user.pk} minutos=15"])
