import secrets
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connections
from django.test import RequestFactory, TransactionTestCase

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from cuentas.admin_services import crear_usuario, editar_usuario, token_formulario
from cuentas.models import Usuario


class AdminTransactionTests(TransactionTestCase):
    def request_for(self, actor):
        request = RequestFactory().post("/cuenta/administracion/")
        request.user = actor
        request.session = {"corredor_id": None}
        return request

    def test_mutual_disable_leaves_one_active_admin_and_only_one_committed_log(self):
        a = Usuario.objects.create_user(username="admin_carrera_a", rol="ADMIN", email="a@example.invalid")
        b = Usuario.objects.create_user(username="admin_carrera_b", rol="ADMIN", email="b@example.invalid")
        requests = [self.request_for(a), self.request_for(b)]
        tokens = [token_formulario(requests[0], "usuario_editar", b), token_formulario(requests[1], "usuario_editar", a)]
        barrier = Barrier(2)

        def desactivar(i, objetivo):
            try:
                barrier.wait(timeout=15)
                editar_usuario(requests[i], objetivo.pk, {"username": objetivo.username, "rol": "ADMIN", "is_active": False}, tokens[i])
                return "confirmado"
            except PermissionDenied:
                return "rechazado"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(desactivar, 0, b), pool.submit(desactivar, 1, a)]
            outcomes = [job.result(timeout=30) for job in jobs]
        self.assertCountEqual(outcomes, ["confirmado", "rechazado"])
        self.assertEqual(Usuario.objects.filter(rol="ADMIN", is_active=True).count(), 1)
        self.assertEqual(LogOperacion.objects.count(), 1)

    def test_real_deferred_audit_fk_failure_at_commit_rolls_back_created_user(self):
        actor = Usuario.objects.create_user(username="admin_commit_ficticio", rol="ADMIN")
        request = self.request_for(actor)
        token = token_formulario(request, "usuario_nuevo")
        original = AuditoriaService.registrar_administrativa
        password = secrets.token_urlsafe(32)

        def invalidar_actor(**kwargs):
            kwargs["usuario_id"] = 9999999999
            return original(**kwargs)

        with patch.object(AuditoriaService, "registrar_administrativa", side_effect=invalidar_actor):
            with self.assertRaises(IntegrityError):
                crear_usuario(request, {"username": "revertido_commit", "rol": "ADMIN", "email": "nuevo@example.invalid", "is_active": True,
                                       "password1": password, "password2": password}, token)
        self.assertFalse(Usuario.objects.filter(username="revertido_commit").exists())
        self.assertFalse(LogOperacion.objects.exists())
