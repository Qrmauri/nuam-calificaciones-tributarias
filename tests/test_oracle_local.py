import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from scripts.init_oracle_env import create_oracle_env


class OracleLocalTests(SimpleTestCase):
    def test_generates_separate_database_secrets_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            (project / ".env.oracle.example").write_text(
                "ORACLE_LOCAL_USER=nuam_app\nORACLE_LOCAL_PASSWORD=\nORACLE_ADMIN_PASSWORD=\n", encoding="utf-8"
            )
            target = create_oracle_env(project)
            original = target.read_text(encoding="utf-8")
            values = dict(line.split("=", 1) for line in original.splitlines())
            self.assertNotEqual(values["ORACLE_LOCAL_PASSWORD"], values["ORACLE_ADMIN_PASSWORD"])
            self.assertTrue(all(len(values[key]) >= 24 for key in ("ORACLE_LOCAL_PASSWORD", "ORACLE_ADMIN_PASSWORD")))
            self.assertTrue((project / ".secrets").is_dir())
            with self.assertRaises(FileExistsError):
                create_oracle_env(project)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    @override_settings(ORACLE_LOCAL_DEVELOPMENT=False)
    def test_seed_is_disabled_outside_the_local_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "cuentas.json"
            with self.assertRaises(CommandError):
                call_command("crear_usuarios_demo", archivo_credenciales=target)
            self.assertFalse(target.exists())

    @override_settings(ORACLE_LOCAL_DEVELOPMENT=True)
    def test_seed_never_overwrites_existing_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "cuentas.json"
            target.write_text("contenido previo", encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("crear_usuarios_demo", archivo_credenciales=target)
            self.assertEqual(target.read_text(encoding="utf-8"), "contenido previo")
