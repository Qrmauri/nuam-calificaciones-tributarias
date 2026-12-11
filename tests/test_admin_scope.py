from unittest.mock import Mock

from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, SimpleTestCase

from auditoria.services import AuditoriaService
from cuentas.access import Accion, actor_operativo_bloqueado, contexto_de_sesion, corredor_de_sesion, filtrar_por_corredor
from cuentas.models import Usuario


class AdminScopeTests(SimpleTestCase):
    def request(self, corredor=None):
        request = RequestFactory().post("/calificaciones/nueva/", {"corredor_id": "999"})
        request.user = Usuario(pk=5, username="administrador_ficticio", rol="ADMIN", corredor_id=None)
        request.session = {"corredor_id": corredor}
        return request

    def test_global_admin_can_manage_but_needs_session_corredor_for_operations(self):
        request = self.request()
        contexto = contexto_de_sesion(request)
        for accion in (Accion.GESTIONAR_USUARIOS, Accion.GESTIONAR_CORREDORES, Accion.SELECCIONAR_CORREDOR,
                       Accion.INGRESAR, Accion.CARGAR, Accion.LOG_GLOBAL):
            self.assertTrue(contexto.permite(accion))
        with self.assertRaises(PermissionDenied):
            corredor_de_sesion(request)

    def test_selected_scope_filters_even_admin_and_ignores_post_corredor(self):
        request, queryset = self.request(7), Mock()
        self.assertEqual(corredor_de_sesion(request), 7)
        filtrar_por_corredor(queryset, request)
        queryset.filter.assert_called_once_with(corredor_id=7)
        self.assertIsNone(request.user.corredor_id)

    def test_invalid_admin_session_values_are_rejected(self):
        for valor in (True, "7", 0, -1, {"$ne": None}):
            with self.subTest(valor=valor), self.assertRaises(PermissionDenied):
                contexto_de_sesion(self.request(valor))

    def test_other_roles_do_not_receive_administration_permissions(self):
        for rol in ("OPERADOR", "REVISION"):
            request = self.request(7)
            request.user.rol, request.user.corredor_id = rol, 7
            for accion in (Accion.GESTIONAR_USUARIOS, Accion.GESTIONAR_CORREDORES, Accion.SELECCIONAR_CORREDOR):
                with self.assertRaises(PermissionDenied):
                    contexto_de_sesion(request).exigir(accion)

    def test_permission_version_changes_session_hash_without_changing_password(self):
        user = self.request().user
        hash_before, password_before = user.get_session_auth_hash(), user.password
        user.version_acceso += 1
        self.assertNotEqual(hash_before, user.get_session_auth_hash())
        self.assertEqual(password_before, user.password)

    def test_write_and_admin_audit_require_transaction(self):
        with self.assertRaises(RuntimeError):
            actor_operativo_bloqueado(self.request(7), Accion.CARGAR)
        with self.assertRaises(RuntimeError):
            AuditoriaService.registrar_administrativa(usuario_id=5, entidad="USUARIO", objetivo_id=1,
                operacion="ALTA_USUARIO", antes={}, despues={"id": 1})
