import secrets
from unittest.mock import patch

from django.db import DatabaseError
from django.test import Client, TestCase
from django.urls import reverse

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.models import Calificacion
from cuentas.models import Usuario
from oracle_tests.test_cargas import CargasFixtureMixin
from tests.test_ingreso_manual import datos_ingreso


class AdminHttpTests(CargasFixtureMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = Usuario.objects.create_user(username="admin_http_ficticio", rol="ADMIN", email="admin@example.invalid")
        self.login(self.admin)

    def login(self, user, client=None):
        client = client or self.client
        client.force_login(user)
        session = client.session
        session["corredor_id"] = user.corredor_id
        session.save()
        return client

    def token(self, name, args=(), client=None):
        response = (client or self.client).get(reverse("cuentas:" + name, args=args))
        self.assertEqual(response.status_code, 200)
        return response.context["form"]["token"].value()

    def select(self, corredor, client=None, **extra):
        client = client or self.client
        response = client.post(reverse("cuentas:seleccionar-corredor"), {
            "corredor": corredor.pk if corredor else "", "destino": "cuentas:administracion",
            "token": self.token("seleccionar-corredor", client=client), **extra})
        self.assertEqual(response.status_code, 302)

    def edit(self, user, client=None, **extra):
        client = client or self.client
        data = {"username": user.username, "rol": user.rol, "email": user.email, "is_active": "on" if user.is_active else "",
                "token": self.token("usuario-editar", [user.pk], client), **extra}
        return client.post(reverse("cuentas:usuario-editar", args=[user.pk]), data)

    def test_global_admin_dashboard_and_scope_required_without_get_side_effects(self):
        self.assertContains(self.client.get(reverse("cuentas:administracion")), "Gestionar usuarios")
        for name in ("calificaciones:listado", "calificaciones:nuevo", "cargas:listado", "cargas:nueva"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("cuentas:seleccionar-corredor"), response.url)
        self.assertFalse(LogOperacion.objects.exists())
        self.assertEqual(self.client.post(reverse("calificaciones:nuevo"), datos_ingreso()).status_code, 403)
        self.assertEqual(self.client.get(reverse("cuentas:mi-corredor")).status_code, 403)

    def test_listing_title_names_active_corredor_only_for_admin(self):
        self.select(self.a)
        response = self.client.get(reverse("calificaciones:listado"))
        self.assertContains(response, f"<h1>Calificaciones de {self.a.nombre}</h1>", html=True)
        response = self.login(self.op, Client()).get(reverse("calificaciones:listado"))
        self.assertContains(response, "<h1>Calificaciones de mi corredor</h1>", html=True)

    def test_selector_csrf_signed_token_and_redirect_whitelist(self):
        client = self.login(self.admin, Client(enforce_csrf_checks=True))
        token = self.token("seleccionar-corredor", client=client)
        url = reverse("cuentas:seleccionar-corredor")
        data = {"corredor": self.a.pk, "destino": "cuentas:administracion", "token": token}
        self.assertEqual(client.post(url, data).status_code, 403)
        csrf = client.cookies["csrftoken"].value
        response = client.post(url, {**data, "csrfmiddlewaretoken": csrf, "token": token+"alterado"})
        self.assertContains(response, "formulario venció")
        response = client.post(url, {**data, "csrfmiddlewaretoken": csrf, "destino": "https://example.org"})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(client.session["corredor_id"])
        response = client.post(url, {**data, "csrfmiddlewaretoken": csrf})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.session["corredor_id"], self.a.pk)
        self.assertEqual(LogOperacion.objects.get().entidad, "CONTEXTO")

    def test_selection_ignores_query_and_invalid_model_choice_is_rejected(self):
        response = self.client.get(reverse("cuentas:seleccionar-corredor"), {"corredor_id": self.b.pk})
        self.assertIsNone(self.client.session["corredor_id"])
        response = self.client.post(reverse("cuentas:seleccionar-corredor"), {"corredor": 9999999999,
            "destino": "cuentas:administracion", "token": response.context["form"]["token"].value()})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(LogOperacion.objects.exists())

    def test_other_roles_cannot_access_management_even_with_superuser_flags(self):
        Usuario.objects.filter(pk=self.op.pk).update(is_staff=True, is_superuser=True)
        self.op.refresh_from_db()
        for user in (self.op, self.revision):
            self.login(user)
            routes = [("administracion", []), ("seleccionar-corredor", []), ("usuarios", []),
                      ("usuario-nuevo", []), ("usuario-editar", [self.admin.pk]), ("usuario-clave", [self.admin.pk]),
                      ("corredores", []), ("corredor-nuevo", []), ("corredor-editar", [self.a.pk])]
            for name, args in routes:
                url = reverse("cuentas:"+name, args=args)
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertIn(self.client.post(url, {}).status_code, (403, 405))
        self.assertFalse(LogOperacion.objects.exists())

    def test_create_user_selected_scope_and_password_never_echoed(self):
        self.select(self.a)
        password = secrets.token_urlsafe(32)
        data = {"username": "nueva_http", "rol": "OPERADOR", "is_active": "on", "password1": password,
                "password2": password+"otra", "corredor_id": self.b.pk, "is_superuser": "on",
                "token": self.token("usuario-nuevo")}
        response = self.client.post(reverse("cuentas:usuario-nuevo"), data)
        self.assertContains(response, "contraseñas no coinciden")
        self.assertNotContains(response, password)
        response = self.client.post(reverse("cuentas:usuario-nuevo"), {**data, "password2": password})
        self.assertRedirects(response, reverse("cuentas:usuarios"))
        user = Usuario.objects.get(username="nueva_http")
        self.assertEqual(user.corredor_id, self.a.pk)
        self.assertTrue(user.check_password(password))
        self.assertFalse(user.is_superuser)

    def test_role_or_assignment_change_invalidates_old_sessions_and_new_login_has_new_scope(self):
        other = self.login(self.op, Client())
        response = self.edit(self.op, rol="REVISION")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(other.get(reverse("cuentas:cuenta")).status_code, 302)
        self.op.refresh_from_db()
        self.assertEqual(self.op.corredor_id, self.a.pk)
        self.login(self.op, other)
        self.assertEqual(other.get(reverse("cargas:nueva")).status_code, 403)
        self.select(self.b)
        self.assertEqual(self.edit(self.op, asignar_corredor="on").status_code, 302)
        self.assertEqual(other.get(reverse("cuentas:cuenta")).status_code, 302)
        self.op.refresh_from_db()
        self.login(self.op, other)
        self.assertEqual(other.get(reverse("cuentas:mi-corredor")).json()["id"], self.b.pk)

    def test_disable_and_password_reset_revoke_sessions_without_changing_other_accounts(self):
        other = self.login(self.op, Client())
        password = secrets.token_urlsafe(32)
        response = self.client.post(reverse("cuentas:usuario-clave", args=[self.op.pk]), {
            "password1": password, "password2": password, "token": self.token("usuario-clave", [self.op.pk])})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(other.get(reverse("cuentas:cuenta")).status_code, 302)
        self.op.refresh_from_db()
        self.assertTrue(self.op.check_password(password))
        self.login(self.op, other)
        self.assertEqual(self.edit(self.op, is_active="").status_code, 302)
        self.assertEqual(other.get(reverse("cuentas:cuenta")).status_code, 302)
        self.assertEqual(self.client.get(reverse("cuentas:administracion")).status_code, 200)

    def test_self_protection_and_own_account_rename_preserves_only_current_session(self):
        self.assertContains(self.edit(self.admin, is_active=""), "No puedes desactivarte")
        self.assertContains(self.edit(self.admin, rol="OPERADOR"), "No puedes desactivarte")
        other = self.login(self.admin, Client())
        self.assertEqual(self.edit(self.admin, username="admin_renombrado_http").status_code, 302)
        self.assertEqual(self.client.get(reverse("cuentas:administracion")).status_code, 200)
        self.assertEqual(other.get(reverse("cuentas:administracion")).status_code, 302)

    def test_corredor_management_escapes_html_and_stale_form_cannot_overwrite(self):
        token = self.token("corredor-nuevo")
        response = self.client.post(reverse("cuentas:corredor-nuevo"), {"nombre": "<script>QA</script>", "token": token})
        self.assertRedirects(response, reverse("cuentas:corredores"))
        self.assertContains(self.client.get(reverse("cuentas:corredores")), "&lt;script&gt;QA&lt;/script&gt;")
        token = self.token("corredor-editar", [self.a.pk])
        url = reverse("cuentas:corredor-editar", args=[self.a.pk])
        self.assertEqual(self.client.post(url, {"nombre": "Nuevo A", "token": token}).status_code, 302)
        self.assertContains(self.client.post(url, {"nombre": "Antiguo A", "token": token}), "registro cambió")

    def test_admin_local_califications_and_mongo_reports_are_isolated_after_selection(self):
        carga = self.preparar()
        self.select(self.b)
        for name, args in (("detalle", [carga.pk]), ("fila", [carga.pk, 2]), ("rechazos", [carga.pk])):
            self.assertEqual(self.client.get(reverse("cargas:"+name, args=args)).status_code, 404)
        self.assertEqual(self.client.post(reverse("cargas:confirmar", args=[carga.pk])).status_code, 404)
        self.select(self.a)
        response = self.client.get(reverse("cargas:detalle", args=[carga.pk]))
        self.assertContains(response, "Confirmar filas válidas")
        self.assertEqual(self.client.post(reverse("cargas:confirmar", args=[carga.pk])).status_code, 302)
        item = Calificacion.objects.get()
        self.select(self.b)
        self.assertEqual(self.client.get(reverse("calificaciones:detalle", args=[item.pk])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("calificaciones:listado"), {"corredor_id": self.a.pk}), item.instrumento)

    def test_admin_manual_preview_cannot_be_confirmed_after_scope_change(self):
        self.select(self.a)
        response = self.client.post(reverse("calificaciones:nuevo"), datos_ingreso())
        token = response.context["token"]
        self.select(self.b)
        self.assertEqual(self.client.post(reverse("calificaciones:confirmar"), {"token": token}).status_code, 403)
        self.assertFalse(Calificacion.objects.exists())

    def test_global_audit_admin_events_are_read_only_and_hidden_from_local_reviewer(self):
        self.select(self.a)
        self.edit(self.op, rol="REVISION")
        log = LogOperacion.objects.get(entidad="USUARIO")
        response = self.client.get(reverse("auditoria:detalle", args=[log.pk]))
        self.assertContains(response, "Cambios registrados")
        self.assertContains(response, self.op.username)
        self.assertNotContains(response, "Factores auditados")
        self.assertEqual(self.client.post(reverse("auditoria:detalle", args=[log.pk]), {}).status_code, 405)
        self.login(self.revision)
        self.assertEqual(self.client.get(reverse("auditoria:detalle", args=[log.pk])).status_code, 404)

    def test_audit_failure_returns_safe_error_without_saving_user_or_echoing_password(self):
        password = secrets.token_urlsafe(32)
        token = self.token("usuario-nuevo")
        with patch.object(AuditoriaService, "registrar_administrativa", side_effect=DatabaseError("dato-interno-no-mostrar")):
            response = self.client.post(reverse("cuentas:usuario-nuevo"), {"username": "no_persistir", "rol": "ADMIN", "email": "nuevo@example.invalid",
                "is_active": "on", "password1": password, "password2": password, "token": token})
        self.assertEqual(response.status_code, 503)
        self.assertNotContains(response, "dato-interno-no-mostrar", status_code=503)
        self.assertNotContains(response, password, status_code=503)
        self.assertFalse(Usuario.objects.filter(username="no_persistir").exists())

    def test_password_validation_rejects_weak_password_and_preserves_intentional_spaces(self):
        url = reverse("cuentas:usuario-nuevo")
        data = {"username": "clave_http_ficticia", "rol": "ADMIN", "email": "nuevo@example.invalid", "is_active": "on",
                "password1": "12345678", "password2": "12345678", "token": self.token("usuario-nuevo")}
        self.assertEqual(self.client.post(url, data).status_code, 200)
        self.assertFalse(Usuario.objects.filter(username=data["username"]).exists())
        password = " " + secrets.token_urlsafe(32) + " "
        self.assertEqual(self.client.post(url, {**data, "password1": password, "password2": password}).status_code, 302)
        self.assertTrue(Usuario.objects.get(username=data["username"]).check_password(password))
