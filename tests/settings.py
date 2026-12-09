"""Configuración de pruebas sin conexiones reales ni secretos persistentes."""

import os
import secrets

os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(48))

from config.settings import *  # noqa: E402,F403

ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

# Sin collectstatic en pruebas: el almacenamiento con manifiesto exigiría staticfiles.json.
STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# Las pruebas con base usan SQLite en memoria: no prueban particularidades de Oracle
# (por ejemplo, NULL en restricciones UNIQUE). Esas se validan con check_connections y migrate.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

# Pruebas más rápidas y sin ruido de los avisos de seguridad esperados.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LOGGING = {"version": 1, "disable_existing_loggers": False, "root": {"level": "CRITICAL"}}
import warnings  # noqa: E402

warnings.filterwarnings("ignore", message="No directory at")
