"""CAR-01: Oracle no admite menos rechazos totales que rechazos de la revisión."""
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from cargas.models import Carga
from cuentas.models import Corredor, Usuario


def crear_carga(**totales):
    corredor = Corredor.objects.create(nombre="Totales ficticios")
    usuario = Usuario.objects.create_user(username=f"totales_{corredor.pk}", rol="OPERADOR", corredor=corredor)
    datos = dict(total_leidas=10, total_validas=8, rechazadas_validacion=2, total_rechazadas=2)
    datos.update(totales)
    return Carga.objects.create(
        corredor=corredor, usuario=usuario, tipo="FACTORES", nombre_archivo="ficticio.csv",
        hash_archivo="0" * 64, hash_informe="0" * 64, version_csv="1", version_reglas="1", **datos)


class TotalesDeCargaTests(TestCase):
    def test_rechaza_el_caso_imposible(self):
        with self.assertRaisesMessage(IntegrityError, "CARGA_RECHAZOS_CK"), transaction.atomic():
            crear_carga(total_creadas=9, total_rechazadas=0)

    def test_tambien_al_actualizar(self):
        carga = crear_carga()
        with self.assertRaisesMessage(IntegrityError, "CARGA_RECHAZOS_CK"), transaction.atomic():
            Carga.objects.filter(pk=carga.pk).update(total_rechazadas=1)

    def test_admite_los_cierres_validos(self):
        crear_carga(total_creadas=8)                        # todo lo válido entró
        crear_carga(total_creadas=5, total_rechazadas=5)    # además hubo fallos al confirmar
        crear_carga(estado="CANCELADA")


class MigracionDeTotalesTests(TransactionTestCase):
    ANTES, DESPUES = ("cargas", "0001_initial"), ("cargas", "0002_carga_rechazos_ck")

    def tearDown(self):
        Carga.objects.all().delete()
        MigrationExecutor(connection).migrate([self.DESPUES])

    def test_con_datos_imposibles_avisa_y_no_cambia_nada(self):
        MigrationExecutor(connection).migrate([self.ANTES])
        crear_carga(total_creadas=9, total_rechazadas=0)
        with self.assertRaisesMessage(RuntimeError, "no se cambió nada"):
            MigrationExecutor(connection).migrate([self.DESPUES])
        self.assertEqual(Carga.objects.get().total_rechazadas, 0)

    def test_reintento_con_la_restriccion_ya_creada(self):
        from django.db.migrations.recorder import MigrationRecorder
        MigrationRecorder(connection).record_unapplied(*self.DESPUES)  # corte antes de registrar
        MigrationExecutor(connection).migrate([self.DESPUES])
        self.assertIn(self.DESPUES, MigrationRecorder(connection).applied_migrations())
