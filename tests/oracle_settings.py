"""Pruebas reales: Oracle crea un esquema temporal separado del de la aplicación."""

import os
import secrets

from tests.settings import *  # noqa: F403

# El runner de Oracle requiere permisos de creación y eliminación de esquemas de prueba.
# No apuntar este usuario a un esquema preexistente con datos.
DATABASES["default"]["TEST"] = {  # noqa: F405
    "USER": os.getenv("ORACLE_TEST_USER", "nuam_test_temporal"),
    "PASSWORD": secrets.token_hex(12) + "aA9",
}

# Clave efimera exclusiva del esquema temporal; nunca usa claves de la instalacion.
from cryptography.fernet import Fernet
from pathlib import Path
import tempfile
TOTP_KEY_FILE = str(Path(tempfile.gettempdir()) / f"nuam_totp_tests_{os.getpid()}.key")
Path(TOTP_KEY_FILE).write_bytes(Fernet.generate_key())
