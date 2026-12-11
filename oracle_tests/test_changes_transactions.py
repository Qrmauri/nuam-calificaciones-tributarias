from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connections
from django.test import TransactionTestCase

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.changes import confirmar_modificacion
from calificaciones.models import Calificacion
from cuentas.models import Usuario
from oracle_tests.test_changes import ChangesFixture, fuente_bolsa


class ChangesTransactionTests(ChangesFixture, TransactionTestCase):
    def test_real_deferred_log_fk_failure_at_commit_rolls_back_manual_changes(self):
        item = self.alta()
        token = self.preview(item, f8="0.1", f9="0.9")
        original = AuditoriaService.registrar_cambio

        def bad_actor(**kwargs):
            kwargs["usuario_id"] = 9999999999
            return original(**kwargs)

        with patch.object(AuditoriaService, "registrar_cambio", side_effect=bad_actor):
            with self.assertRaises(IntegrityError):
                confirmar_modificacion(self.request(), token)
        item.refresh_from_db()
        self.assertEqual(item.version, 1)
        self.assertEqual(LogOperacion.objects.count(), 1)

    def competir(self, item):
        other = Usuario.objects.create_user(username="rev_concurrente", rol="REVISION", corredor=self.a)
        requests = [self.request(), self.request(other)]
        tokens = [self.preview(item, req, f8="0.1", f9="0.9") for req in requests]
        barrier = Barrier(2)

        def run(index):
            try:
                barrier.wait(timeout=15)
                confirmar_modificacion(requests[index], tokens[index])
                return "confirmado"
            except ValidationError:
                return "conflicto"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run, i) for i in range(2)]
            outcomes = [job.result(timeout=40) for job in jobs]
        self.assertCountEqual(outcomes, ["confirmado", "conflicto"])

    def test_separate_connections_cannot_overwrite_same_reviewed_version(self):
        item = self.alta()
        self.competir(item)
        item.refresh_from_db()
        self.assertEqual(item.version, 2)
        self.assertEqual(LogOperacion.objects.filter(operacion="MODIFICA_MANUAL").count(), 1)

    def test_concurrent_bolsa_overlays_create_only_one_local_and_one_audit(self):
        source = fuente_bolsa()
        self.competir(source)
        self.assertEqual(Calificacion.objects.filter(corredor=self.a).count(), 1)
        self.assertEqual(LogOperacion.objects.filter(operacion="MODIFICA_MANUAL").count(), 1)
