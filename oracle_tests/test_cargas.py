from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError
from django.test import RequestFactory, TestCase
from django.utils import timezone
from pymongo.errors import ServerSelectionTimeoutError

from auditoria.models import LogOperacion
from calificaciones.models import Calificacion, FactorCalificacion
from cargas.models import Carga
from cargas.processing import confirmar_carga
from cargas.repositories.mongo import MongoValidationReportRepository
from cargas.validation import InformeNoDisponible, cancelar_carga, preparar_carga
from cuentas.models import Corredor, Usuario
from tests.test_csv_format import archivo_csv, fila_csv


class CargasFixtureMixin:
    def setUp(self):
        self.a = Corredor.objects.create(nombre="A ficticio cargas")
        self.b = Corredor.objects.create(nombre="B ficticio cargas")
        self.op = Usuario.objects.create_user(username="cargas_op", rol="OPERADOR", corredor=self.a)
        self.op2 = Usuario.objects.create_user(username="cargas_op2", rol="OPERADOR", corredor=self.a)
        self.otro = Usuario.objects.create_user(username="cargas_b", rol="OPERADOR", corredor=self.b)
        self.revision = Usuario.objects.create_user(username="cargas_rev", rol="REVISION", corredor=self.a)
        self.request = self.request_for(self.op)

    def request_for(self, user):
        request = RequestFactory().post("/cargas/", {"corredor_id": 999999})
        request.user, request.session = user, {"corredor_id": user.corredor_id}
        return request

    def preparar(self, *filas, tipo="FACTORES", request=None):
        return preparar_carga(request or self.request, contenido=archivo_csv(*(filas or [fila_csv(tipo)]), tipo=tipo),
                              nombre_archivo="ficticio.csv", tipo=tipo)

    def tearDown(self):
        ids = [str(pk) for pk in Carga.objects.values_list("pk", flat=True)]
        with MongoValidationReportRepository() as repo:
            repo._database["informes_validacion"].delete_many({"carga_id": {"$in": ids}})


class OracleMongoCargasTests(CargasFixtureMixin, TestCase):
    def test_preview_reports_all_rows_without_writing_definitive_data_and_cancel(self):
        carga = self.preparar(fila_csv(), fila_csv(f8="ABC"), fila_csv())
        self.assertEqual((carga.total_leidas, carga.total_validas, carga.total_rechazadas), (3, 1, 2))
        self.assertEqual(carga.estado, "LISTA")
        self.assertFalse(Calificacion.objects.exists())
        self.assertFalse(LogOperacion.objects.exists())
        with MongoValidationReportRepository() as repo:
            self.assertEqual(len(repo.obtener(self.request, carga.pk)["validacion"]["filas"]), 3)
        carga = cancelar_carga(self.request, carga.pk)
        self.assertEqual(carga.estado, "CANCELADA")
        self.assertEqual((carga.canceladas, carga.pendientes), (1, 0))
        with self.assertRaises(ValidationError):
            confirmar_carga(self.request, carga.pk)
        self.assertFalse(Calificacion.objects.exists())

    def test_amounts_and_direct_factors_confirm_with_balanced_totals_and_one_log_per_row(self):
        for tipo in ("MONTOS", "FACTORES"):
            carga = self.preparar(fila_csv(tipo, instrumento=f"FICTICIO-{tipo}"), tipo=tipo)
            carga = confirmar_carga(self.request, carga.pk)
            self.assertEqual((carga.estado, carga.total_creadas, carga.total_actualizadas, carga.total_rechazadas), ("COMPLETADA", 1, 0, 0))
            self.assertEqual(carga.pendientes, 0)
            item = Calificacion.objects.get(instrumento=f"FICTICIO-{tipo}")
            self.assertEqual(item.ultima_carga_id, carga.pk)
            self.assertEqual(item.corredor_id, self.a.pk)
            self.assertEqual(item.factores.count(), 26)
            self.assertEqual(LogOperacion.objects.filter(carga=carga).count(), 1)

    def test_updates_preserve_key_and_audit_before_and_after(self):
        first = confirmar_carga(self.request, self.preparar().pk)
        item = Calificacion.objects.get()
        second = self.preparar(fila_csv(f8="0.5", f9="0.5", descripcion="Corregido"))
        with MongoValidationReportRepository() as repo:
            expected = repo.obtener(self.request, second.pk)["validacion"]["filas"][0]["esperado"]
        self.assertEqual(expected, {"accion": "ACTUALIZAR", "id": item.pk, "version": 1})
        carga = confirmar_carga(self.request, second.pk)
        item.refresh_from_db()
        self.assertEqual((carga.total_creadas, carga.total_actualizadas), (0, 1))
        self.assertEqual(item.version, 2)
        self.assertEqual(Calificacion.objects.count(), 1)
        log = LogOperacion.objects.get(carga=second)
        self.assertEqual(log.antes["factores"]["8"], "0.60000000")
        self.assertEqual(log.despues["factores"]["8"], "0.50000000")
        self.assertEqual(log.operacion, "ACTUALIZA_CSV")
        self.assertEqual(item.factores.count(), 26)

    def test_repeated_confirmation_and_same_file_new_upload_do_not_duplicate_records(self):
        carga = confirmar_carga(self.request, self.preparar().pk)
        confirmar_carga(self.request, carga.pk)
        self.assertEqual(LogOperacion.objects.count(), 1)
        carga2 = confirmar_carga(self.request, self.preparar().pk)
        self.assertEqual(carga2.total_actualizadas, 1)
        self.assertEqual(Calificacion.objects.count(), 1)
        self.assertEqual(LogOperacion.objects.count(), 2)

    def test_changes_after_preview_reject_update_and_insert_conflicts(self):
        source = self.preparar()
        competing_insert = self.preparar()
        confirmar_carga(self.request, source.pk)
        rejected_insert = confirmar_carga(self.request, competing_insert.pk)
        self.assertEqual(rejected_insert.total_rechazadas, 1)
        stale_update = self.preparar(fila_csv(f8="0.5", f9="0.5"))
        fresh_update = self.preparar(fila_csv(f8="0.4", f9="0.6"))
        confirmar_carga(self.request, fresh_update.pk)
        rejected_update = confirmar_carga(self.request, stale_update.pk)
        self.assertEqual(rejected_update.total_rechazadas, 1)
        self.assertEqual(LogOperacion.objects.count(), 2)

    def test_audit_failure_rolls_back_only_failed_row_and_other_rows_continue(self):
        carga = self.preparar(fila_csv(instrumento="FICTICIO-FALLA"), fila_csv(instrumento="FICTICIO-OK", secuencia="2"))
        from auditoria.services import AuditoriaService
        original = AuditoriaService.registrar_csv
        def fail_first(**kwargs):
            if kwargs["fila"] == 2:
                raise DatabaseError("simulado")
            return original(**kwargs)
        with patch("cargas.processing.AuditoriaService.registrar_csv", side_effect=fail_first):
            carga = confirmar_carga(self.request, carga.pk)
        self.assertEqual((carga.total_creadas, carga.total_rechazadas, carga.pendientes), (1, 1, 0))
        self.assertEqual(list(Calificacion.objects.values_list("instrumento", flat=True)), ["FICTICIO-OK"])
        self.assertEqual(FactorCalificacion.objects.count(), 26)
        self.assertEqual(LogOperacion.objects.count(), 1)

    def test_mongo_failure_after_oracle_commit_is_recovered_without_reapplying(self):
        carga = self.preparar(fila_csv(), fila_csv(instrumento="SEGUNDO", secuencia="2"))
        with patch.object(MongoValidationReportRepository, "registrar_resultado", side_effect=ServerSelectionTimeoutError("offline")):
            with self.assertRaises(InformeNoDisponible):
                confirmar_carga(self.request, carga.pk)
        carga.refresh_from_db()
        self.assertEqual(carga.estado, "PAUSADA")
        self.assertEqual(carga.total_creadas, 1)
        self.assertEqual(LogOperacion.objects.count(), 1)
        carga = confirmar_carga(self.request, carga.pk)
        self.assertEqual((carga.estado, carga.total_creadas, carga.pendientes), ("COMPLETADA", 2, 0))
        self.assertEqual(LogOperacion.objects.count(), 2)
        self.assertEqual(list(Calificacion.objects.values_list("version", flat=True)), [1, 1])

    def test_unavailable_mongo_before_confirm_or_during_preview_writes_no_calification(self):
        with patch.object(MongoValidationReportRepository, "guardar", side_effect=ServerSelectionTimeoutError("offline")):
            bad = self.preparar()
        self.assertEqual(bad.estado, "ERROR_INFORME")
        good = self.preparar()
        with patch.object(MongoValidationReportRepository, "obtener", side_effect=ServerSelectionTimeoutError("offline")):
            with self.assertRaises(InformeNoDisponible):
                confirmar_carga(self.request, good.pk)
        self.assertFalse(Calificacion.objects.exists())
        self.assertFalse(LogOperacion.objects.exists())

    def test_report_tampering_is_detected_by_hash_in_oracle(self):
        carga = self.preparar()
        with MongoValidationReportRepository() as repo:
            repo._database["informes_validacion"].update_one({"carga_id": str(carga.pk)},
                {"$set": {"validacion.filas.0.limpio.datos.descripcion": "alterado"}})
        with self.assertRaises(ValidationError):
            confirmar_carga(self.request, carga.pk)
        self.assertFalse(Calificacion.objects.exists())

    def test_foreign_corredor_other_author_and_review_cannot_confirm(self):
        from django.http import Http404
        carga = self.preparar()
        with self.assertRaises(Http404):
            confirmar_carga(self.request_for(self.otro), carga.pk)
        for user in (self.op2, self.revision):
            with self.assertRaises(PermissionDenied):
                confirmar_carga(self.request_for(user), carga.pk)
        self.assertFalse(Calificacion.objects.exists())

    def test_zero_valid_rows_cannot_be_confirmed_and_stale_account_cannot_write(self):
        carga = self.preparar(fila_csv(f8="ABC"))
        self.assertEqual(carga.estado, "SIN_VALIDAS")
        with self.assertRaises(ValidationError):
            confirmar_carga(self.request, carga.pk)
        valid = self.preparar()
        Usuario.objects.filter(pk=self.op.pk).update(rol="REVISION")
        with self.assertRaises(PermissionDenied):
            confirmar_carga(self.request, valid.pk)
        self.assertFalse(LogOperacion.objects.exists())

    def test_active_process_is_not_stolen_but_expired_one_can_resume(self):
        carga = self.preparar()
        Carga.objects.filter(pk=carga.pk).update(estado="PROCESANDO", token_proceso=uuid4(), bloqueo_hasta=timezone.now()+timedelta(minutes=2))
        with self.assertRaises(ValidationError):
            confirmar_carga(self.request, carga.pk)
        Carga.objects.filter(pk=carga.pk).update(bloqueo_hasta=timezone.now()-timedelta(seconds=1))
        carga = confirmar_carga(self.request, carga.pk)
        self.assertEqual(carga.estado, "COMPLETADA")
