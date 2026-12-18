from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from cuentas import otp
from cuentas.admin_forms import UsuarioAdminForm
from cuentas.forms import CodigoOTPForm
from cuentas.models import Usuario
from cuentas.views import IngresoView, verificar_otp


class OTPPolicyTests(SimpleTestCase):
    def user(self, **kwargs):
        return Usuario(pk=1, username="ficticio", rol="OPERADOR", corredor_id=1,
                       email="persona@example.invalid", **kwargs)

    def test_admin_always_requires_otp_even_with_flag_off(self):
        self.assertTrue(Usuario(rol="ADMIN", otp_habilitado=False).requiere_otp)
        for rol in ("OPERADOR", "REVISION"):
            self.assertFalse(Usuario(rol=rol).requiere_otp)
            self.assertTrue(Usuario(rol=rol, otp_habilitado=True).requiere_otp)

    def test_code_is_six_ascii_digits_and_keeps_leading_zeros(self):
        form = CodigoOTPForm({"codigo": "000042"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["codigo"], "000042")
        for value in ("12345", "1234567", "１２３４５６", "1e1234", "abcdef"):
            self.assertFalse(CodigoOTPForm({"codigo": value}).is_valid())

    def test_admin_and_optional_accounts_require_email_in_admin_form(self):
        datos = {"username": "ficticio", "rol": "ADMIN", "token": "x"}
        form = UsuarioAdminForm(datos)
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)
        datos.update(rol="REVISION", otp_habilitado=True)
        self.assertIn("email", UsuarioAdminForm(datos).errors)
        datos.update(email="persona@example.invalid")
        self.assertTrue(UsuarioAdminForm(datos).is_valid())

    def test_expiry_version_password_email_and_role_are_bound(self):
        user = self.user(otp_habilitado=True)
        now = timezone.now()
        token = uuid4()
        record = SimpleNamespace(identificador=token, creado=now,
            firma_acceso=user.get_session_auth_hash(), destinatario=user.email)
        self.assertTrue(otp._vigente(user, record, str(token), now))
        self.assertFalse(otp._vigente(user, record, str(token), now+timedelta(minutes=10)))
        self.assertFalse(otp._vigente(user, record, str(uuid4()), now))
        for field, value in (("version_acceso", 2), ("email", "otra@example.invalid"),
                             ("password", "otro-hash"), ("is_active", False), ("otp_habilitado", False)):
            before = getattr(user, field)
            setattr(user, field, value)
            self.assertFalse(otp._vigente(user, record, str(token), now), field)
            setattr(user, field, before)

    def test_password_step_never_logs_in_required_account(self):
        request = RequestFactory().post(reverse("cuentas:ingresar"), {"next": "https://externo.invalid"})
        request.session = MagicMock()
        view = IngresoView()
        view.setup(request)
        form = Mock()
        form.get_user.return_value = Usuario(pk=1, rol="ADMIN")
        with patch("cuentas.views.otp.emitir", return_value=({"usuario": 1, "identificador": str(uuid4())}, True)), \
                patch("cuentas.views.auth_login") as login:
            response = view.form_valid(form)
        login.assert_not_called()
        request.session.flush.assert_called_once()
        self.assertEqual(response.url, reverse("cuentas:verificar-otp"))

    def test_send_failure_is_generic_and_does_not_log_in(self):
        request = RequestFactory().post(reverse("cuentas:ingresar"))
        request.session = Mock()
        view = IngresoView()
        view.setup(request)
        form = Mock()
        form.get_user.return_value = Usuario(pk=1, rol="ADMIN")
        with patch("cuentas.views.otp.emitir", side_effect=otp.OTPNoDisponible), \
                patch.object(view, "form_invalid", return_value="rechazado"), patch("cuentas.views.auth_login") as login:
            self.assertEqual(view.form_valid(form), "rechazado")
        form.add_error.assert_called_once_with(None, otp.ERROR_ENVIO)
        login.assert_not_called()

    def test_pending_session_is_not_an_authenticated_session(self):
        request = RequestFactory().get(reverse("cuentas:verificar-otp"))
        request.user = AnonymousUser()
        request.session = {otp.PENDIENTE: {"usuario": 1, "identificador": "invalido"}}
        response = verificar_otp(request)
        self.assertEqual(response.url, reverse("cuentas:ingresar"))
        self.assertNotIn("_auth_user_id", request.session)

    def test_verification_and_resend_require_csrf_and_resend_is_post_only(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        for route in ("verificar-otp", "reenviar-otp"):
            self.assertEqual(client.post(reverse("cuentas:"+route), {"codigo": "123456"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("cuentas:reenviar-otp")).status_code, 405)
