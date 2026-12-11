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
