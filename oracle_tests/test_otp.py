import json
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from smtplib import SMTPException
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import authenticate
from django.core import mail
from django.core.management import call_command
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connections
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from cuentas import otp
from cuentas.admin_services import editar_usuario, snapshot_usuario, token_formulario
from cuentas.models import CodigoOTP, Corredor, Usuario


class OTPOracleTests(TestCase):
    def setUp(self):
        self.password = secrets.token_urlsafe(32)
        self.a = Corredor.objects.create(nombre="OTP corredor A ficticio")
        self.b = Corredor.objects.create(nombre="OTP corredor B ficticio")
        self.admin = Usuario.objects.create_user(username="admin_otp", password=self.password,
            rol="ADMIN", email="admin@example.invalid")
        self.op = Usuario.objects.create_user(username="op_otp", password=self.password,
            rol="OPERADOR", corredor=self.a, email="op@example.invalid", otp_habilitado=True)
        self.client = Client()
        mail.get_connection()
        mail.outbox.clear()

    def iniciar(self, user=None, client=None, **extra):
        return (client or self.client).post(reverse("cuentas:ingresar"), {
            "username": (user or self.admin).username, "password": self.password, **extra})

    def codigo(self):
        return re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()

    def verificar(self, codigo=None, client=None, **extra):
        return (client or self.client).post(reverse("cuentas:verificar-otp"), {
            "codigo": self.codigo() if codigo is None else codigo, **extra})

    def adelantar_reenvio(self, user=None):
        CodigoOTP.objects.filter(usuario=user or self.admin).update(creado=timezone.now()-timedelta(seconds=61))

    def test_admin_password_alone_has_no_auth_or_corredor_and_cannot_open_protected_pages(self):
        response = self.iniciar(corredor_id=self.b.pk)
        self.assertRedirects(response, reverse("cuentas:verificar-otp"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertNotIn("corredor_id", self.client.session)
        for name in ("cuentas:administracion", "calificaciones:listado", "cargas:listado"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)
        self.assertEqual(mail.outbox[-1].to, [self.admin.email])

    def test_correct_code_only_once_hash_and_leading_zero(self):
        with patch("cuentas.otp.secrets.randbelow", return_value=42):
            self.iniciar()
        self.assertEqual(self.codigo(), "000042")
        record = CodigoOTP.objects.get(usuario=self.admin)
        self.assertNotEqual(record.codigo_hash, self.codigo())
        self.assertNotIn(self.codigo(), json.dumps(self.client.session.get(otp.PENDIENTE)))
        datos = dict(self.client.session[otp.PENDIENTE])
        old_session = self.client.session.session_key
        self.assertEqual(self.verificar().status_code, 302)
        self.assertEqual(str(self.client.session["_auth_user_id"]), str(self.admin.pk))
        self.assertIsNone(self.client.session["corredor_id"])
        self.assertNotEqual(old_session, self.client.session.session_key)
        self.assertNotIn(otp.PENDIENTE, self.client.session)
        self.assertIsNone(otp.consumir(datos, self.codigo()))
        record.refresh_from_db()
        self.assertTrue(record.usado)

    def test_optional_operator_verification_binds_real_corredor(self):
        self.iniciar(self.op, corredor_id=self.b.pk)
        self.verificar(corredor_id=self.b.pk)
        self.assertEqual(self.client.session["corredor_id"], self.a.pk)
        self.assertEqual(self.client.get(reverse("cuentas:mi-corredor")).json()["id"], self.a.pk)

    def test_optional_off_preserves_password_login_for_operator_and_revision(self):
        for rol in ("OPERADOR", "REVISION"):
            Usuario.objects.filter(pk=self.op.pk).update(rol=rol, otp_habilitado=False)
            self.op.refresh_from_db()
            self.assertEqual(self.iniciar(self.op).status_code, 302)
            self.assertIn("_auth_user_id", self.client.session)
            self.client.logout()
        self.assertEqual(mail.outbox, [])

    def test_code_expired_at_ten_minutes_cannot_authenticate(self):
        self.iniciar()
        CodigoOTP.objects.filter(usuario=self.admin).update(creado=timezone.now()-timedelta(minutes=10))
        self.verificar()
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertNotIn(otp.PENDIENTE, self.client.session)

    def test_five_invalid_attempts_including_bad_format_block_correct_code(self):
        self.iniciar()
        code = self.codigo()
        bad = "000000" if code != "000000" else "999999"
        for value in (bad, "abcdef", "", "１２３４５６", bad):
            self.assertContains(self.verificar(value), otp.ERROR_CODIGO)
        self.verificar(code)
        record = CodigoOTP.objects.get(usuario=self.admin)
        self.assertEqual(record.intentos, 5)
        self.assertTrue(record.usado)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_resend_is_rate_limited_cross_browser_and_invalidates_old_code(self):
        self.iniciar()
        old = self.codigo()
        old_pending = dict(self.client.session[otp.PENDIENTE])
        original = CodigoOTP.objects.get(usuario=self.admin).identificador
        self.assertEqual(self.client.post(reverse("cuentas:reenviar-otp")).status_code, 429)
        other = Client()
        self.iniciar(client=other)
        self.assertNotIn(otp.PENDIENTE, other.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(CodigoOTP.objects.get(usuario=self.admin).identificador, original)
        self.adelantar_reenvio()
        nuevo = (int(old)+1) % 10**6
        with patch("cuentas.otp.secrets.randbelow", return_value=nuevo):
            self.client.post(reverse("cuentas:reenviar-otp"))
        self.assertIsNone(otp.consumir(old_pending, old))
        self.assertContains(self.verificar(old), otp.ERROR_CODIGO)
        self.assertEqual(self.verificar().status_code, 302)
        self.assertEqual(CodigoOTP.objects.filter(usuario=self.admin).count(), 1)

    def test_new_password_login_after_cooldown_invalidates_other_browser(self):
        self.iniciar()
        old = self.codigo()
        self.adelantar_reenvio()
        other = Client()
        self.iniciar(client=other)
        self.verificar(old)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.verificar(client=other).status_code, 302)
        self.assertIn("_auth_user_id", other.session)

    def test_password_lock_still_works_and_rejects_pending_otp(self):
        self.iniciar()
        code = self.codigo()
        for _ in range(5):
            Client().post(reverse("cuentas:ingresar"), {"username": self.admin.username, "password": "incorrecta"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.esta_bloqueado())
        self.verificar(code)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_disabled_or_changed_email_password_version_reject_pending(self):
        self.iniciar()
        datos = self.client.session[otp.PENDIENTE]
        code = self.codigo()
        original = Usuario.objects.get(pk=self.admin.pk)
        for cambios in ({"is_active": False}, {"email": "cambio@example.invalid"},
                        {"version_acceso": 100}, {"password": "otro-hash"}):
            Usuario.objects.filter(pk=self.admin.pk).update(**cambios)
            self.assertIsNone(otp.consumir(datos, code))
            Usuario.objects.filter(pk=self.admin.pk).update(is_active=True, email=original.email,
                version_acceso=original.version_acceso, password=original.password)

    def test_no_mail_or_invalid_mail_has_no_bypass_and_no_pending_auth(self):
        for value in ("", "no-es-correo"):
            Usuario.objects.filter(pk=self.admin.pk).update(email=value)
            response = self.iniciar()
            self.assertContains(response, otp.ERROR_ENVIO)
            self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(mail.outbox, [])

    def test_smtp_failure_is_generic_no_500_and_failed_code_cannot_be_consumed(self):
        with patch("cuentas.otp.send_mail", side_effect=SMTPException("secreto-que-no-debe-aparecer")):
            response = self.iniciar()
        self.assertRedirects(response, reverse("cuentas:verificar-otp"), fetch_redirect_response=False)
        response = self.client.get(reverse("cuentas:verificar-otp"))
        self.assertContains(response, otp.ERROR_ENVIO)
        self.assertNotContains(response, "secreto-que-no-debe-aparecer")
        self.assertFalse(CodigoOTP.objects.get(usuario=self.admin).entregado)
        self.assertTrue(CodigoOTP.objects.get(usuario=self.admin).usado)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.adelantar_reenvio()
        self.client.post(reverse("cuentas:reenviar-otp"))
        self.assertEqual(self.verificar().status_code, 302)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_console_backend_does_not_print_or_send_codes(self):
        with patch("cuentas.otp.send_mail") as send, patch("sys.stdout", new_callable=StringIO) as output:
            self.iniciar()
        send.assert_not_called()
        self.assertEqual(output.getvalue(), "")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_return_target_safe_and_post_only_destination_is_not_replayed(self):
        self.iniciar(self.op, next=reverse("calificaciones:confirmar"))
        self.assertEqual(self.verificar().url, reverse("calificaciones:listado"))
        self.client.logout()
        self.adelantar_reenvio(self.op)
        self.iniciar(self.op, next="https://externo.invalid")
        self.assertEqual(self.verificar().url, reverse("cuentas:cuenta"))

    def test_mismatched_challenge_cannot_authenticate_with_another_accounts_code(self):
        with patch("cuentas.otp.secrets.randbelow", return_value=123456):
            self.iniciar()
        other = Client()
        with patch("cuentas.otp.secrets.randbelow", return_value=654321):
            self.iniciar(self.op, other)
        self.assertContains(self.verificar(self.codigo()), otp.ERROR_CODIGO)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_verify_screen_has_csrf_no_sensitive_code_and_no_cache(self):
        self.iniciar()
        response = self.client.get(reverse("cuentas:verificar-otp"))
        self.assertContains(response, 'autocomplete="one-time-code"')
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertNotContains(response, self.codigo())
        self.assertIn("no-store", response["Cache-Control"])

    def test_admin_cannot_disable_own_otp_and_email_change_invalidates_pending_and_sessions(self):
        self.iniciar()
        datos = self.client.session[otp.PENDIENTE]
        code = self.codigo()
        request = RequestFactory().post("/")
        request.user = self.admin
        request.session = {"corredor_id": None}
        updated, changed = editar_usuario(request, self.admin.pk, {"username": self.admin.username,
            "rol": "ADMIN", "is_active": True, "email": "nuevo@example.invalid", "otp_habilitado": False},
            token_formulario(request, "usuario_editar", self.admin))
        self.assertTrue(changed)
        self.assertTrue(updated.requiere_otp)
        self.assertIsNone(otp.consumir(datos, code))
        self.assertEqual(LogOperacion.objects.get().despues["correo"], updated.email)

    def test_bootstrap_mail_command_is_audited_and_audit_failure_rolls_back(self):
        out = StringIO()
        call_command("configurar_correo_otp", usuario=self.admin.username, correo="inicial@example.invalid", stdout=out)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.email, "inicial@example.invalid")
        self.assertEqual(LogOperacion.objects.count(), 1)
        with patch.object(AuditoriaService, "registrar_administrativa", side_effect=DatabaseError("simulado")):
            with self.assertRaises(DatabaseError):
                call_command("configurar_correo_otp", usuario=self.admin.username, correo="no-guardar@example.invalid", stdout=out)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.email, "inicial@example.invalid")
        self.assertEqual(LogOperacion.objects.count(), 1)

    def test_migration_invalidates_admin_sessions_without_changing_other_roles(self):
        import importlib
        from django.apps import apps
        from django.db import connection
        self.client.force_login(self.admin)
        session = self.client.session
        session["corredor_id"] = None
        session.save()
        migration = importlib.import_module("cuentas.migrations.0004_usuario_otp_codigootp")
        from types import SimpleNamespace
        migration.invalidar_administradores(apps, SimpleNamespace(connection=connection))
        self.assertEqual(self.client.get(reverse("cuentas:cuenta")).status_code, 302)
        self.op.refresh_from_db()
        self.assertEqual(self.op.version_acceso, 1)


class OTPConcurrencyTests(TransactionTestCase):
    def test_two_simultaneous_verifications_consume_only_once(self):
        user = Usuario.objects.create_user(username="admin_otp_concurrente", rol="ADMIN", email="concurrente@example.invalid")
        datos, sent = otp.emitir(user)
        self.assertTrue(sent)
        code = re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()
        barrier = Barrier(2)

        def verificar():
            try:
                barrier.wait(timeout=15)
                return otp.consumir(datos, code) is not None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(verificar), pool.submit(verificar)]
            outcomes = [job.result(timeout=30) for job in jobs]
        self.assertCountEqual(outcomes, [True, False])
        self.assertEqual(CodigoOTP.objects.get(usuario=user).intentos, 1)
