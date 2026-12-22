"""Configuración local. Oracle es la única base del ORM de la aplicación."""

import os
from pathlib import Path

from dotenv import load_dotenv

from config.environment import env_bool, env_list, env_positive_int, secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
# Las variables inyectadas por Compose tienen prioridad sobre .env.
load_dotenv(BASE_DIR / ".env", override=False)

SECRET_KEY = secret_key()
DEBUG = env_bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "calificaciones.apps.CalificacionesConfig",
    "calculo.apps.CalculoConfig",
    "cargas.apps.CargasConfig",
    "auditoria.apps.AuditoriaConfig",
    "cuentas.apps.CuentasConfig",
    "catalogo.apps.CatalogoConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Antes de ControlAcceso para que sus 403 también lleven X-Frame-Options.
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "cuentas.control_acceso.ControlAccesoMiddleware",
    "cuentas.middleware.ContextoCorredorMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "cuentas.totp_views.ExigirAutenticador",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "cuentas.context_processors.administracion",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"

ORACLE_LOCAL_DEVELOPMENT = env_bool("ORACLE_LOCAL_DEVELOPMENT")
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.oracle",
        "NAME": os.getenv("ORACLE_DSN", ""),
        "USER": os.getenv("ORACLE_USER", ""),
        "PASSWORD": os.getenv("ORACLE_PASSWORD", ""),
        # Cada hilo de gunicorn reutiliza su conexión y la comprueba antes de usarla. Abrir una por
        # solicitud, con varios usuarios a la vez, hace que Oracle rechace conexiones (ORA-12516).
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "tcp_connect_timeout": env_positive_int("ORACLE_CONNECT_TIMEOUT_SECONDS", 5),
            "retry_count": 0,
        },
    }
}
MONGO = {
    "HOST": os.getenv("MONGO_HOST", "mongo"),
    "PORT": env_positive_int("MONGO_PORT", 27017),
    "DATABASE": os.getenv("MONGO_DATABASE", "nuam_validaciones"),
    "USER": os.getenv("MONGO_APP_USER", ""),
    "PASSWORD": os.getenv("MONGO_APP_PASSWORD", ""),
    "TIMEOUT_MS": env_positive_int("MONGO_TIMEOUT_MS", 3000),
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Punta_Arenas"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "cuentas:ingresar"
LOGIN_REDIRECT_URL = "cuentas:cuenta"
LOGOUT_REDIRECT_URL = "cuentas:ingresar"
SESSION_COOKIE_AGE = 1800
SESSION_SAVE_EVERY_REQUEST = True
AUTHENTICATION_BACKENDS = ["cuentas.bloqueo.BackendConBloqueo"]
LOGIN_MAX_INTENTOS = env_positive_int("LOGIN_MAX_INTENTOS", 5)
LOGIN_BLOQUEO_MINUTOS = env_positive_int("LOGIN_BLOQUEO_MINUTOS", 15)
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = env_positive_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL")
EMAIL_TIMEOUT = env_positive_int("EMAIL_TIMEOUT", 10)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@example.invalid")
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; "
    "base-uri 'self'; object-src 'none'"
)
LOGGING = {"version": 1, "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": os.getenv("DJANGO_LOG_LEVEL", "INFO").upper()},
    "loggers": {"django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
                "nuam.seguridad": {"handlers": ["console"], "level": "WARNING", "propagate": False}}}
# Local: HTTP en loopback (NUAM_HTTPS=false). Producción detrás de un proxy TLS:
# NUAM_HTTPS=true activa redirección, cookies Secure y HSTS. El proxy debe
# sobrescribir X-Forwarded-Proto; nunca reenviar el valor que mande el cliente.
NUAM_HTTPS = env_bool("NUAM_HTTPS")
if NUAM_HTTPS:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    # El healthcheck de Compose consulta http://127.0.0.1:8000/health/live/ sin TLS.
    SECURE_REDIRECT_EXEMPT = [r"^health/live/$"]

# Ruta privada; no contiene la clave. Preparar antes de permitir enrolamiento TOTP.
TOTP_KEY_FILE = os.getenv("TOTP_KEY_FILE", "")
