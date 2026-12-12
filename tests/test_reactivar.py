from importlib import import_module
from unittest.mock import MagicMock

from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, SimpleTestCase

from auditoria.models import LogOperacion
from calificaciones import changes
from cuentas.models import Usuario

migracion = import_module("auditoria.migrations.0009_reactivacion_manual")


class CambioEstadoTests(SimpleTestCase):
    def log(self, operacion, antes, despues):
        return LogOperacion(operacion=operacion, antes=antes, despues=despues)

    def test_state_change_is_readable_and_other_operations_have_none(self):
        vigente, anulada = {"estado": "VIGENTE"}, {"estado": "ANULADA"}
        anulacion = self.log("ANULA_MANUAL", vigente, anulada)
        self.assertEqual(anulacion.cambio_estado, "Vigente → Anulada")
        self.assertTrue(anulacion.solo_estado)
        reactivacion = self.log("REACTIVA_MANUAL", anulada, vigente)
        self.assertEqual(reactivacion.cambio_estado, "Anulada → Vigente")
        self.assertEqual(reactivacion.get_operacion_display(), "Reactivación manual")
        # Corregir una anulada también la deja vigente, pero ahí sí cambian otros datos.
        self.assertEqual(self.log("MODIFICA_MANUAL", anulada, vigente).cambio_estado, "Anulada → Vigente")
        self.assertFalse(self.log("MODIFICA_MANUAL", anulada, vigente).solo_estado)
        for antes, despues in ((vigente, vigente), ({}, vigente), ({"nombre": "A"}, {"nombre": "B"})):
            self.assertEqual(self.log("MODIFICA_MANUAL", antes, despues).cambio_estado, "")


class PermisoReactivarTests(SimpleTestCase):
    def request(self, rol, corredor=7):
        request = RequestFactory().post("/calificaciones/1/reactivar/")
        request.user = Usuario(pk=5, username="ficticio", rol=rol, corredor_id=None if rol == "ADMIN" else 7)
        request.session = {"corredor_id": corredor}
        return request

    def test_only_those_who_annul_can_reactivate_and_admin_needs_corredor(self):
        for request in (self.request("OPERADOR"), self.request("ADMIN", None)):
            with self.assertRaises(PermissionDenied):
                changes._contexto(request, "REACTIVAR")
        for rol in ("REVISION", "ADMIN"):
            self.assertEqual(changes._contexto(self.request(rol), "REACTIVAR").corredor_id, 7)


class MigracionReactivarTests(SimpleTestCase):
    def editor(self, fila):
        editor = MagicMock()
        editor.connection.cursor.return_value.__enter__.return_value.fetchone.return_value = fila
        return editor

    def test_missing_or_invalid_trigger_stops_the_migration(self):
        migracion.comprobar_trigger(None, self.editor(("VALID",)))
        for fila in (None, ("INVALID",)):
            with self.assertRaises(RuntimeError):
                migracion.comprobar_trigger(None, self.editor(fila))

    def test_reverse_is_refused_before_touching_constraints_if_there_are_reactivations(self):
        apps = MagicMock()
        existe = apps.get_model.return_value.objects.using.return_value.filter.return_value.exists
        existe.return_value = False
        migracion.impedir_perdida(apps, MagicMock())
        existe.return_value = True
        with self.assertRaises(RuntimeError):
            migracion.impedir_perdida(apps, MagicMock())
        operaciones = migracion.Migration.operations
        self.assertIs(operaciones[-1].reverse_code, migracion.impedir_perdida)
        self.assertIs(operaciones[-1].code, migracion.comprobar_trigger)
        self.assertIs(operaciones[0].reverse_code, migracion.comprobar_trigger)
