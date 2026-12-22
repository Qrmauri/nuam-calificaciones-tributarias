"""MIG-01: la 0009 se puede volver a ejecutar aunque se corte después de cualquier cambio.

Oracle confirma cada cambio de estructura por separado, así que un corte deja la
migración a medias y sin registrar. Aquí el corte se simula en el esquema temporal.
"""
from unittest.mock import patch

from django.db import connection
from django.db.backends.oracle.schema import DatabaseSchemaEditor
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase

ANTES = ("auditoria", "0008_remove_logoperacion_log_carga_fila_ck_and_more")
DESPUES = ("auditoria", "0009_reactivacion_manual")
NOMBRES = ("log_carga_fila_ck", "log_entidad_ck")


class Corte(Exception):
    pass


def migrar(destino):
    MigrationExecutor(connection).migrate([destino])


def restricciones():
    """Nombre y condición tal como quedaron en Oracle."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT CONSTRAINT_NAME, SEARCH_CONDITION FROM USER_CONSTRAINTS "
                       "WHERE TABLE_NAME = 'LOG_OPERACION' AND CONSTRAINT_TYPE = 'C'")
        return {n.lower(): c for n, c in cursor.fetchall() if n.lower() in NOMBRES}


def registrada():
    return DESPUES in MigrationRecorder(connection).applied_migrations()


class Reintento0009Tests(TransactionTestCase):
    def tearDown(self):
        ejecutor = MigrationExecutor(connection)
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())

    def cortar_tras(self, cambios, destino):
        """Ejecuta la migración y la interrumpe justo después del cambio número `cambios`."""
        hechos = []

        def envolver(original):
            def metodo(editor, *args, **kwargs):
                original(editor, *args, **kwargs)
                hechos.append(1)
                if len(hechos) == cambios:
                    raise Corte()
            return metodo

        with patch.object(DatabaseSchemaEditor, "add_constraint", envolver(DatabaseSchemaEditor.add_constraint)), \
             patch.object(DatabaseSchemaEditor, "remove_constraint", envolver(DatabaseSchemaEditor.remove_constraint)):
            with self.assertRaises(Corte):
                migrar(destino)

    def comprobar_reintento(self, origen, destino, queda_registrada):
        migrar(origen)
        condiciones_origen = restricciones()
        migrar(destino)
        condiciones_destino = restricciones()
        self.assertEqual(set(condiciones_destino), set(NOMBRES))
        self.assertNotEqual(condiciones_origen, condiciones_destino)
        for cambios in (1, 2, 3, 4):
            with self.subTest(corte_tras=cambios):
                migrar(origen)
                self.cortar_tras(cambios, destino)
                self.assertEqual(registrada(), not queda_registrada)
                migrar(destino)
                self.assertEqual(registrada(), queda_registrada)
                self.assertEqual(restricciones(), condiciones_destino)

    def test_aplicar(self):
        self.comprobar_reintento(ANTES, DESPUES, True)

    def test_revertir(self):
        self.comprobar_reintento(DESPUES, ANTES, False)
