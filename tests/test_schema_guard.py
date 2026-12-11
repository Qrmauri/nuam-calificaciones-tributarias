from unittest.mock import patch
from django.core.management.base import CommandError
from django.test import SimpleTestCase
from cuentas.schema_guard import comprobar_esquema


class SchemaGuardTests(SimpleTestCase):
    def test_alternative_tables_are_rejected_before_applying_migrations(self):
        for tablas in (["cuentas_usuario"], ["CALIFICACIONES_CALIFICACION"]):
            with patch("cuentas.schema_guard.connections") as mocked:
                mocked["default"].introspection.table_names.return_value = tablas
                with self.assertRaises(CommandError):
                    comprobar_esquema()

    def test_existing_canonical_or_empty_schema_is_accepted(self):
        for tablas in ([], ["USUARIO", "CALIFICACION", "LOG_OPERACION"]):
            with patch("cuentas.schema_guard.connections") as mocked:
                mocked["default"].introspection.table_names.return_value = tablas
                comprobar_esquema()
