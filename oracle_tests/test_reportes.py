from unittest.mock import patch

from django.db import transaction
from django.test import RequestFactory, TestCase

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.snapshots import snapshot_calificacion
from cargas.csv_format import VERSION_CSV, validar_fila
from cargas.models import Carga
from cargas.oracle import aplicar_merge
from cargas.repositories.mongo import MongoValidationReportRepository
from catalogo.factores import VERSION_REGLAS
from cuentas.models import Corredor, Usuario
from tests.test_csv_format import fila_csv


class OracleMongoRepositoryTests(TestCase):
    def setUp(self):
        self.a = Corredor.objects.create(nombre="A ficticio CSV")
        self.b = Corredor.objects.create(nombre="B ficticio CSV")
        self.usuario = Usuario.objects.create_user(username="csv_a", rol="OPERADOR", corredor=self.a)
        self.otro = Usuario.objects.create_user(username="csv_b", rol="OPERADOR", corredor=self.b)
        self.request = self.request_for(self.usuario)
        self.carga = Carga.objects.create(corredor=self.a, usuario=self.usuario, tipo="FACTORES",
            nombre_archivo="ficticio.csv", hash_archivo="a"*64, hash_informe="b"*64,
            version_csv=VERSION_CSV, version_reglas=VERSION_REGLAS, total_leidas=1,
            total_validas=1, rechazadas_validacion=0)

    def request_for(self, usuario):
        request = RequestFactory().get("/cargas/")
        request.user = usuario
        request.session = {"corredor_id": usuario.corredor_id}
        return request

    def tearDown(self):
        # Solo el UUID creado por esta prueba; no se borra ni se vacía la colección.
        with MongoValidationReportRepository() as repo:
            repo._database["informes_validacion"].delete_one({"corredor_id": self.a.pk, "carga_id": str(self.carga.pk)})

    def test_real_mongo_roundtrip_and_tenant_filter(self):
        with MongoValidationReportRepository() as repo:
            repo.guardar(self.request, self.carga.pk, {"filas": [{"fila": 2, "estado": "VALIDA"}]})
            repo.registrar_resultado(self.request, self.carga.pk, 2, {"estado": "CREADA"})
            doc = repo.obtener(self.request, self.carga.pk)
            self.assertEqual(doc["resultados"]["2"]["estado"], "CREADA")
            self.assertIsNone(repo.obtener(self.request_for(self.otro), self.carga.pk))

    def test_real_merge_insert_update_and_audit(self):
        limpio, errores = validar_fila(fila_csv(descripcion="Pago O'Connor <QA>"), "FACTORES")
        self.assertEqual(errores, [])
        with transaction.atomic():
            item = aplicar_merge(self.request, self.carga, 2, limpio, version_esperada=0)
            AuditoriaService.registrar_csv(calificacion=item, usuario_id=self.usuario.pk, carga=self.carga,
                                          fila=2, antes={}, despues=snapshot_calificacion(item))
        self.assertEqual(item.version, 1)
        self.assertEqual(item.secuencia, 1)
        self.assertEqual(item.canal_ingreso, "ARCHIVO")
        self.assertEqual(item.factores.count(), 26)
        self.assertEqual(LogOperacion.objects.get().despues["campos"]["descripcion"], "Pago O'Connor <QA>")
        antes = snapshot_calificacion(item)
        limpio, _ = validar_fila(fila_csv(f8="0.5", f9="0.5"), "FACTORES")
        with transaction.atomic():
            item = aplicar_merge(self.request, self.carga, 3, limpio, version_esperada=1)
            AuditoriaService.registrar_csv(calificacion=item, usuario_id=self.usuario.pk, carga=self.carga,
                                          fila=3, antes=antes, despues=snapshot_calificacion(item))
        self.assertEqual(item.version, 2)
        self.assertEqual(item.factores.count(), 26)
        self.assertEqual(LogOperacion.objects.count(), 2)
