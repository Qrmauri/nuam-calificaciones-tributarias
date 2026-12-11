import secrets
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse

from cuentas.access import (
    Accion,
    contexto_de_sesion,
    corredor_de_sesion,
    filtrar_por_corredor,
)
from cuentas.middleware import ContextoCorredorMiddleware
from cuentas.models import Usuario
from cuentas.views import IngresoView, mi_corredor


class AccesoTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def request(self, rol=Usuario.Rol.OPERADOR, corredor=1, **query):
        request = self.factory.get("/", query)
        request.user = Usuario(pk=10, username="operador", rol=rol, corredor_id=corredor)
        request.session = {"corredor_id": corredor}
        return request

    def test_query_does_not_change_session_corredor(self):
        request = self.request(corredor_id="999")
        self.assertEqual(corredor_de_sesion(request), 1)

    def test_post_does_not_change_session_corredor(self):
        request = self.request()
        request.method = "POST"
        request.POST = {"corredor_id": "999"}
        self.assertEqual(corredor_de_sesion(request), 1)

    def test_anonymous_cannot_obtain_context(self):
        request = self.request()
        request.user = AnonymousUser()
        with self.assertRaises(PermissionDenied):
            contexto_de_sesion(request)

    def test_inactive_user_is_denied(self):
        request = self.request()
        request.user.is_active = False
        with self.assertRaises(PermissionDenied):
            contexto_de_sesion(request)

    def test_missing_or_mismatched_session_is_denied(self):
        for session in ({}, {"corredor_id": 2}, {"corredor_id": "1"}, {"corredor_id": True}):
            with self.subTest(session=session):
                request = self.request()
                request.session = session
                with self.assertRaises(PermissionDenied):
                    contexto_de_sesion(request)

    def test_admin_has_global_audit_but_no_local_corredor(self):
        request = self.request(Usuario.Rol.ADMIN, None)
        contexto = contexto_de_sesion(request)
        self.assertTrue(contexto.permite(Accion.LOG_GLOBAL))
        self.assertFalse(contexto.permite(Accion.MODIFICAR))
        with self.assertRaises(PermissionDenied):
            corredor_de_sesion(request)

    def test_operator_cannot_modify_or_audit(self):
        contexto = contexto_de_sesion(self.request())
        self.assertTrue(contexto.permite(Accion.INGRESAR))
        self.assertTrue(contexto.permite(Accion.CARGAR))
        for accion in (Accion.MODIFICAR, Accion.ANULAR, Accion.LOG_LOCAL, Accion.LOG_GLOBAL):
            with self.assertRaises(PermissionDenied):
                contexto.exigir(accion)

    def test_revision_cannot_create_or_access_global_audit(self):
        contexto = contexto_de_sesion(self.request(Usuario.Rol.REVISION))
        self.assertTrue(contexto.permite(Accion.MODIFICAR))
        self.assertTrue(contexto.permite(Accion.ANULAR))
        self.assertFalse(contexto.permite(Accion.INGRESAR))
        self.assertFalse(contexto.permite(Accion.LOG_GLOBAL))

    def test_superuser_does_not_bypass_business_policy(self):
        request = self.request(Usuario.Rol.ADMIN, None)
        request.user.is_superuser = True
        request.user.is_staff = True
        with self.assertRaises(PermissionDenied):
            contexto_de_sesion(request).exigir(Accion.MODIFICAR)

    def test_queryset_is_always_filtered_with_session_value(self):
        request = self.request(corredor_id="999")
        queryset = Mock()
        filtrar_por_corredor(queryset, request)
        queryset.filter.assert_called_once_with(corredor_id=1)

    def test_filter_denies_global_admin_instead_of_returning_all(self):
        queryset = Mock()
        with self.assertRaises(PermissionDenied):
            filtrar_por_corredor(queryset, self.request(Usuario.Rol.ADMIN, None))
        queryset.filter.assert_not_called()

    def test_mi_corredor_reads_only_trusted_id(self):
        request = self.request(corredor_id="999")
        with patch("cuentas.views.Corredor.objects.get", return_value=SimpleNamespace(pk=1, nombre="A")) as get:
            response = mi_corredor(request)
        get.assert_called_once_with(pk=1)
        self.assertEqual(response.content, b'{"id": 1, "nombre": "A"}')

    def test_session_mismatch_logs_out_before_reaching_view(self):
        request = self.request()
        request.session["corredor_id"] = 2
        endpoint = Mock()
        with patch("cuentas.middleware.logout") as logout:
            with self.assertRaises(PermissionDenied):
                ContextoCorredorMiddleware(endpoint)(request)
        logout.assert_called_once_with(request)
        endpoint.assert_not_called()

    def test_login_binds_corredor_from_account_and_ignores_external_next(self):
        request = self.factory.post(
            reverse("cuentas:ingresar"), {"corredor_id": "999", "next": "https://untrusted.invalid"}
        )
        request.session = {}
        user = Usuario(pk=1, username="a", rol=Usuario.Rol.OPERADOR, corredor_id=7)
        form = Mock()
        form.get_user.return_value = user
        view = IngresoView()
        view.setup(request)
        with patch("cuentas.views.auth_login") as login:
            response = view.form_valid(form)
        login.assert_called_once_with(request, user)
        self.assertEqual(request.session["corredor_id"], 7)
        self.assertEqual(response.url, reverse("cuentas:cuenta"))

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse("cuentas:cuenta"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("cuentas:ingresar")))

    def test_login_has_csrf_and_no_corredor_input(self):
        response = self.client.get(reverse("cuentas:ingresar"))
        self.assertContains(response, "csrfmiddlewaretoken")
        self.assertNotContains(response, 'name="corredor_id"')

    def test_login_post_requires_csrf(self):
        from django.test import Client

        response = Client(enforce_csrf_checks=True).post(reverse("cuentas:ingresar"), {})
        self.assertEqual(response.status_code, 403)

    def test_logout_get_is_not_allowed(self):
        self.assertEqual(self.client.get(reverse("cuentas:salir")).status_code, 405)


class UsuarioValidationTests(SimpleTestCase):
    def test_local_roles_require_corredor(self):
        for rol in (Usuario.Rol.OPERADOR, Usuario.Rol.REVISION):
            with self.assertRaises(ValidationError):
                Usuario(username="a", rol=rol).clean()

    def test_global_admin_requires_no_corredor(self):
        with self.assertRaises(ValidationError):
            Usuario(username="a", rol=Usuario.Rol.ADMIN, corredor_id=1).clean()

    def test_unknown_role_is_rejected(self):
        with self.assertRaises(ValidationError):
            Usuario(username="a", rol="UNKNOWN", corredor_id=1).clean()

    def test_password_is_hashed_without_database_access(self):
        user = Usuario(username="a", rol=Usuario.Rol.OPERADOR, corredor_id=1)
        password = secrets.token_urlsafe(32)
        user.set_password(password)
        self.assertNotEqual(user.password, password)
        self.assertTrue(user.check_password(password))
