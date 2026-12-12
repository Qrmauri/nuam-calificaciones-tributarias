import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from cuentas.models import Corredor, Usuario


@override_settings(ORACLE_LOCAL_DEVELOPMENT=True)
class OracleDemoTests(TestCase):
    def test_creates_five_separate_non_privileged_accounts_with_hashed_passwords(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "cuentas.json"
            output = StringIO()
            call_command("crear_usuarios_demo", archivo_credenciales=target, stdout=output)
            accounts = json.loads(target.read_text(encoding="utf-8"))["cuentas"]
            self.assertEqual(Usuario.objects.count(), 5)
            self.assertEqual(Corredor.objects.count(), 2)
            self.assertEqual(len({account["password"] for account in accounts}), 5)
            for account in accounts:
                user = Usuario.objects.get(username=account["usuario"])
                self.assertTrue(user.check_password(account["password"]))
                self.assertNotEqual(user.password, account["password"])
                self.assertNotIn(account["password"], output.getvalue())
                self.assertFalse(user.is_superuser)
                self.assertFalse(user.is_staff)
                self.assertEqual(user.rol, account["rol"])
                self.assertEqual(user.corredor.nombre if user.corredor_id else None, account["corredor"])

    def test_existing_accounts_are_not_reset_or_partially_created(self):
        Usuario.objects.create_user(username="administrador", rol="ADMIN")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "cuentas.json"
            with self.assertRaises(CommandError):
                call_command("crear_usuarios_demo", archivo_credenciales=target)
            self.assertFalse(target.exists())
        self.assertEqual(Usuario.objects.count(), 1)
        self.assertEqual(Corredor.objects.count(), 0)

    def test_previous_admin_name_blocks_a_second_admin(self):
        Usuario.objects.create_user(username="auditor", rol="ADMIN")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "cuentas.json"
            with self.assertRaisesMessage(CommandError, "Administración → Usuarios"):
                call_command("crear_usuarios_demo", archivo_credenciales=target)
            self.assertFalse(target.exists())
        self.assertEqual(Usuario.objects.filter(rol="ADMIN").count(), 1)
        self.assertEqual(Corredor.objects.count(), 0)
