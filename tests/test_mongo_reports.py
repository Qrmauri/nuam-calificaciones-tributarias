from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import RequestFactory, SimpleTestCase, override_settings

from cargas.repositories.mongo import MongoValidationReportRepository
from cuentas.models import Usuario
from tests.test_mongo_repository import mongo_config


class MongoReportScopeTests(SimpleTestCase):
    def request(self, rol="OPERADOR", corredor=10):
        request = RequestFactory().get("/cargas/", {"corredor_id": "999"})
        request.user = Usuario(pk=1, username="ficticio", rol=rol, corredor_id=corredor)
        request.session = {"corredor_id": corredor}
        return request

    def test_every_query_and_write_uses_session_corredor(self):
        request, carga_id = self.request(), uuid4()
        with override_settings(MONGO=mongo_config()), patch("cargas.repositories.mongo.MongoClient") as client:
            collection = client.return_value.__getitem__.return_value.__getitem__.return_value
            collection.update_one.return_value.matched_count = 1
            with MongoValidationReportRepository() as repo:
                repo.guardar(request, carga_id, {"filas": [], "corredor_id": 999})
                repo.obtener(request, carga_id)
                repo.registrar_resultado(request, carga_id, 2, {"estado": "CREADA"})
            inserted = collection.insert_one.call_args.args[0]
            self.assertEqual(inserted["corredor_id"], 10)
            self.assertEqual(collection.find_one.call_args.args[0], {"corredor_id": 10, "carga_id": str(carga_id)})
            self.assertEqual(collection.update_one.call_args.args[0]["corredor_id"], 10)
            self.assertFalse(collection.update_one.call_args.kwargs["upsert"])

    def test_review_reads_local_reports_but_cannot_write_and_admin_has_no_local_access(self):
        with override_settings(MONGO=mongo_config()), patch("cargas.repositories.mongo.MongoClient"):
            with MongoValidationReportRepository() as repo:
                repo.obtener(self.request("REVISION"), uuid4())
                with self.assertRaises(PermissionDenied):
                    repo.guardar(self.request("REVISION"), uuid4(), {})
                with self.assertRaises(PermissionDenied):
                    repo.obtener(self.request("ADMIN", None), uuid4())

    def test_untrusted_query_operators_and_invalid_row_numbers_cannot_be_filters(self):
        with override_settings(MONGO=mongo_config()), patch("cargas.repositories.mongo.MongoClient") as client:
            with MongoValidationReportRepository() as repo:
                with self.assertRaises(ValidationError):
                    repo.obtener(self.request(), {"$ne": None})
                for fila in ("2", True, 0, 502, {"$ne": None}):
                    with self.assertRaises(ValidationError):
                        repo.registrar_resultado(self.request(), uuid4(), fila, {})
            collection = client.return_value.__getitem__.return_value.__getitem__.return_value
            collection.find_one.assert_not_called()
            collection.update_one.assert_not_called()

    def test_missing_report_cannot_be_upserted_when_marking_a_result(self):
        with override_settings(MONGO=mongo_config()), patch("cargas.repositories.mongo.MongoClient") as client:
            collection = client.return_value.__getitem__.return_value.__getitem__.return_value
            collection.update_one.return_value.matched_count = 0
            with MongoValidationReportRepository() as repo, self.assertRaises(ValidationError):
                repo.registrar_resultado(self.request(), uuid4(), 2, {"estado": "CREADA"})
