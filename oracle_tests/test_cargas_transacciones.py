from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connections
from django.test import RequestFactory, TransactionTestCase

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.models import Calificacion, FactorCalificacion
from cargas.models import Carga
from cargas.processing import confirmar_carga
from cargas.repositories.mongo import MongoValidationReportRepository
from cargas.validation import preparar_carga
from cuentas.models import Corredor, Usuario
from tests.test_csv_format import archivo_csv, fila_csv


class OracleCargaTransactionTests(TransactionTestCase):
    def setUp(self):
        self.corredor = Corredor.objects.create(nombre="Ficticio transacciones CSV")
        self.usuario = Usuario.objects.create_user(username="transaccion_csv", rol="OPERADOR", corredor=self.corredor)
        self.request = self.request_for()
        self.carga = preparar_carga(self.request,
            contenido=archivo_csv(fila_csv(instrumento="FILA-UNO"), fila_csv(instrumento="FILA-DOS", secuencia="2")),
            tipo="FACTORES", nombre_archivo="ficticio-transacciones.csv")

    def request_for(self):
        request = RequestFactory().post("/cargas/")
        request.user, request.session = self.usuario, {"corredor_id": self.corredor.pk}
        return request

    def tearDown(self):
        with MongoValidationReportRepository() as repo:
            repo._database["informes_validacion"].delete_one({"corredor_id": self.corredor.pk, "carga_id": str(self.carga.pk)})

    def test_real_commit_failure_on_deferred_log_fk_rolls_back_only_that_row(self):
        original = AuditoriaService.registrar_csv
        def invalidar_actor(**kwargs):
            if kwargs["fila"] == 2:
                kwargs["usuario_id"] = 9999999999
            return original(**kwargs)
        self.assertTrue(connections["default"].get_autocommit())
        with patch("cargas.processing.AuditoriaService.registrar_csv", side_effect=invalidar_actor):
            carga = confirmar_carga(self.request, self.carga.pk)
        self.assertTrue(connections["default"].get_autocommit())
        self.assertEqual((carga.estado, carga.total_creadas, carga.total_rechazadas), ("COMPLETADA", 1, 1))
        self.assertEqual(list(Calificacion.objects.values_list("instrumento", flat=True)), ["FILA-DOS"])
        self.assertEqual(LogOperacion.objects.count(), 1)
        self.assertEqual(FactorCalificacion.objects.count(), 26)

    def test_other_connection_cannot_claim_active_load_or_duplicate_confirmed_rows(self):
        from cargas.processing import _confirmar_fila
        started, release = Event(), Event()
        def esperar(*args, **kwargs):
            if not started.is_set():
                started.set()
                if not release.wait(15):
                    raise RuntimeError("No se liberó la prueba de concurrencia.")
            return _confirmar_fila(*args, **kwargs)
        def worker():
            try:
                return confirmar_carga(self.request_for(), self.carga.pk).estado
            finally:
                connections.close_all()
        with patch("cargas.processing._confirmar_fila", side_effect=esperar), ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(worker)
            try:
                self.assertTrue(started.wait(15))
                with self.assertRaises(ValidationError):
                    confirmar_carga(self.request, self.carga.pk)
            finally:
                release.set()
            self.assertEqual(future.result(timeout=20), "COMPLETADA")
        carga = confirmar_carga(self.request, self.carga.pk)
        self.assertEqual(carga.total_creadas, 2)
        self.assertEqual(Calificacion.objects.count(), 2)
        self.assertEqual(LogOperacion.objects.count(), 2)
        self.assertEqual(set(Calificacion.objects.values_list("version", flat=True)), {1})
