from pathlib import Path
from tempfile import TemporaryDirectory
from django.test import SimpleTestCase
from scripts.init_totp_key import preparar
from cryptography.fernet import Fernet


class ClaveTOTPTests(SimpleTestCase):
    def test_crea_clave_valida_y_no_la_regenera(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / '.secrets' / 'totp.key'
            self.assertTrue(preparar(path))
            before = path.read_bytes()
            Fernet(before)
            self.assertFalse(preparar(path))
            self.assertEqual(path.read_bytes(), before)

    def test_clave_invalida_se_conserva_y_falla(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'totp.key'
            path.write_bytes(b'invalida')
            with self.assertRaises(ValueError):
                preparar(path)
            self.assertEqual(path.read_bytes(), b'invalida')
