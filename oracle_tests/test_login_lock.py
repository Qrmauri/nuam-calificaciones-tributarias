import secrets
from datetime import timedelta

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
        self.assertContains(response, "Usuario o contraseña incorrectos")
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
