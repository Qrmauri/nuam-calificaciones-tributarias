import json
import secrets
from unittest.mock import patch

from django.contrib.sessions.backends.db import SessionStore
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, transaction
from django.test import RequestFactory, TestCase

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.forms import IngresoManualForm
from calificaciones.services import confirmar_ingreso, preparar_ingreso
from cargas.processing import confirmar_carga
from cuentas.admin_services import (crear_usuario, editar_usuario, guardar_corredor, restablecer_clave,
                                    seleccionar_corredor, token_formulario)
from cuentas.models import Corredor, Usuario
from oracle_tests.test_cargas import CargasFixtureMixin
from tests.test_ingreso_manual import datos_ingreso


class AdminServiceTests(TestCase):
    def setUp(self):
        self.a = Corredor.objects.create(nombre="A ficticio administración")
        self.b = Corredor.objects.create(nombre="B ficticio administración")
        self.admin = Usuario.objects.create_user(username="admin_ficticio", rol="ADMIN", email="admin@example.invalid")
        self.op = Usuario.objects.create_user(username="operador_ficticio", rol="OPERADOR", corredor=self.a)
        self.request = self.request_for(self.admin)

    def request_for(self, user, corredor=None):
        request = RequestFactory().post("/cuenta/administracion/")
        request.user = user
        request.session = SessionStore()
        request.session["corredor_id"] = corredor if user.rol == "ADMIN" else user.corredor_id
        request.session.save()
        return request

    def datos(self, **cambios):
        return {"username": "usuario_nuevo", "rol": "OPERADOR", "is_active": True, "email": "nuevo@example.invalid",
                "password1": self.password, "password2": self.password, **cambios}

    def test_user_creation_uses_selected_corredor_and_never_audits_credentials(self):
        self.password = secrets.token_urlsafe(32)
        self.request.session["corredor_id"] = self.a.pk
        token = token_formulario(self.request, "usuario_nuevo")
        user = crear_usuario(self.request, self.datos(corredor_id=self.b.pk, is_staff=True, is_superuser=True), token)
        self.assertEqual(user.corredor_id, self.a.pk)
        self.assertTrue(user.check_password(self.password))
        self.assertFalse(user.is_staff or user.is_superuser)
        log = LogOperacion.objects.get()
        self.assertEqual((log.entidad, log.objetivo_id, log.operacion), ("USUARIO", user.pk, "ALTA_USUARIO"))
        self.assertIsNone(log.calificacion_id)
        self.assertIsNone(log.corredor_id)
        snapshot = json.dumps(log.despues)
        self.assertTrue(self.password not in snapshot and user.password not in snapshot)

    def test_local_user_needs_selected_corredor_but_admin_account_is_global(self):
        self.password = secrets.token_urlsafe(32)
        with self.assertRaises(ValidationError):
            crear_usuario(self.request, self.datos(), token_formulario(self.request, "usuario_nuevo"))
        user = crear_usuario(self.request, self.datos(rol="ADMIN"), token_formulario(self.request, "usuario_nuevo"))
        self.assertIsNone(user.corredor_id)

    def test_user_creation_or_permission_change_rolls_back_when_admin_audit_fails(self):
        self.password = secrets.token_urlsafe(32)
        token = token_formulario(self.request, "usuario_nuevo")
        with patch.object(AuditoriaService, "registrar_administrativa", side_effect=DatabaseError("simulado")):
            with self.assertRaises(DatabaseError):
                crear_usuario(self.request, self.datos(rol="ADMIN"), token)
        self.assertFalse(Usuario.objects.filter(username="usuario_nuevo").exists())
        token = token_formulario(self.request, "usuario_editar", self.op)
        with patch.object(AuditoriaService, "registrar_administrativa", side_effect=DatabaseError("simulado")):
            with self.assertRaises(DatabaseError):
                editar_usuario(self.request, self.op.pk, {"username": self.op.username, "rol": "REVISION", "is_active": True}, token)
        self.op.refresh_from_db()
        self.assertEqual((self.op.rol, self.op.version_acceso), ("OPERADOR", 1))
        self.assertFalse(LogOperacion.objects.exists())

    def test_role_change_preserves_assignment_unless_explicitly_moved_to_session_scope(self):
        self.request.session["corredor_id"] = self.b.pk
        user, changed = editar_usuario(self.request, self.op.pk, {"username": self.op.username, "rol": "REVISION", "is_active": True},
                                      token_formulario(self.request, "usuario_editar", self.op))
        self.assertTrue(changed)
        self.assertEqual((user.corredor_id, user.version_acceso), (self.a.pk, 2))
        user, _ = editar_usuario(self.request, user.pk, {"username": user.username, "rol": user.rol, "is_active": True,
                                                       "asignar_corredor": True, "corredor_id": self.a.pk},
                                 token_formulario(self.request, "usuario_editar", user))
        self.assertEqual((user.corredor_id, user.version_acceso), (self.b.pk, 3))

    def test_stale_object_stale_actor_and_changed_scope_cannot_save(self):
        token = token_formulario(self.request, "usuario_editar", self.op)
        data = {"username": self.op.username, "rol": "REVISION", "is_active": True}
        editar_usuario(self.request, self.op.pk, data, token)
        with self.assertRaises(ValidationError):
            editar_usuario(self.request, self.op.pk, data, token)
        self.op.refresh_from_db()
        token = token_formulario(self.request, "usuario_editar", self.op)
        self.request.session["corredor_id"] = self.b.pk
        with self.assertRaises(ValidationError):
            editar_usuario(self.request, self.op.pk, data, token)
        token = token_formulario(self.request, "usuario_editar", self.op)
        Usuario.objects.filter(pk=self.admin.pk).update(version_acceso=2)
        with self.assertRaises(PermissionDenied):
            editar_usuario(self.request, self.op.pk, data, token)

    def test_cannot_disable_or_demote_own_admin_and_noop_does_not_add_log(self):
        for datos in ({"rol": "OPERADOR", "is_active": True}, {"rol": "ADMIN", "is_active": False}):
            with self.assertRaises(ValidationError):
                editar_usuario(self.request, self.admin.pk, {"username": self.admin.username, **datos},
                               token_formulario(self.request, "usuario_editar", self.admin))
        user, changed = editar_usuario(self.request, self.admin.pk, {"username": self.admin.username, "rol": "ADMIN", "is_active": True},
                                      token_formulario(self.request, "usuario_editar", self.admin))
        self.assertFalse(changed)
        self.assertEqual(user.version_acceso, 1)
        self.assertFalse(LogOperacion.objects.exists())

    def test_password_reset_increments_auth_version_without_secret_in_log(self):
        password = secrets.token_urlsafe(32)
        user = restablecer_clave(self.request, self.op.pk, password, password, token_formulario(self.request, "usuario_clave", self.op))
        self.assertTrue(user.check_password(password))
        self.assertEqual(user.version_acceso, 2)
        log = LogOperacion.objects.get()
        self.assertEqual(log.operacion, "CLAVE_USUARIO")
        text = json.dumps([log.antes, log.despues])
        self.assertTrue(password not in text and user.password not in text)

    def test_context_selection_and_its_log_are_atomic_and_failed_log_restores_memory(self):
        key = self.request.session.session_key
        token = token_formulario(self.request, "seleccionar")
        with patch.object(AuditoriaService, "registrar_administrativa", side_effect=DatabaseError("simulado")):
            with self.assertRaises(DatabaseError):
                seleccionar_corredor(self.request, self.a.pk, token)
        self.assertIsNone(self.request.session["corredor_id"])
        self.assertIsNone(SessionStore(session_key=key).get("corredor_id"))
        corredor, _ = seleccionar_corredor(self.request, self.a.pk, token)
        self.assertEqual(corredor.pk, self.a.pk)
        self.assertEqual(SessionStore(session_key=key)["corredor_id"], self.a.pk)
        log = LogOperacion.objects.get()
        self.assertEqual((log.entidad, log.operacion), ("CONTEXTO", "CONTEXTO_ADMIN"))

    def test_corredor_creation_rename_and_version_conflict(self):
        corredor, _ = guardar_corredor(self.request, "Corredor <QA>", token_formulario(self.request, "corredor_nuevo"))
        token = token_formulario(self.request, "corredor_editar", corredor)
        corredor, _ = guardar_corredor(self.request, "Renombrado", token, corredor.pk)
        self.assertEqual((corredor.nombre, corredor.version), ("Renombrado", 2))
        with self.assertRaises(ValidationError):
            guardar_corredor(self.request, "Antiguo", token, corredor.pk)
        self.assertEqual(LogOperacion.objects.count(), 2)

    def test_non_admin_cannot_manage_even_with_superuser_flags_and_admin_audit_rejects_secret_keys(self):
        request = self.request_for(self.op)
        request.user.is_superuser = request.user.is_staff = True
        with self.assertRaises(PermissionDenied):
            token_formulario(request, "usuario_nuevo")
        with self.assertRaises(ValueError), transaction.atomic():
            AuditoriaService.registrar_administrativa(usuario_id=self.admin.pk, entidad="USUARIO", objetivo_id=self.op.pk,
                operacion="ACTUALIZA_USUARIO", antes={}, despues={"password": "no guardar"})

    def test_admin_can_save_manual_qualification_only_in_selected_corredor(self):
        self.request.session["corredor_id"] = self.b.pk
        form = IngresoManualForm(datos_ingreso(corredor_id=self.a.pk))
        item, created = confirmar_ingreso(self.request, preparar_ingreso(self.request, form))
        self.assertTrue(created)
        self.assertEqual(item.corredor_id, self.b.pk)
        self.assertEqual(LogOperacion.objects.get().usuario_id, self.admin.pk)


class AdminCargaOverrideTests(CargasFixtureMixin, TestCase):
    def test_admin_can_confirm_an_operator_load_within_selected_corredor_and_actual_actor_is_audited(self):
        carga = self.preparar()
        admin = Usuario.objects.create_user(username="admin_cargas", rol="ADMIN")
        request = self.request_for(admin)
        request.session["corredor_id"] = self.a.pk
        carga = confirmar_carga(request, carga.pk)
        self.assertEqual(carga.total_creadas, 1)
        self.assertEqual(LogOperacion.objects.get(carga=carga).usuario_id, admin.pk)
        self.assertEqual(carga.usuario_id, self.op.pk)
