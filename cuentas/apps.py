from django.apps import AppConfig


class CuentasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "cuentas"

    def ready(self):
        from cuentas import bloqueo  # noqa: F401 registra las señales
        from cuentas import schema_guard  # noqa: F401 protege las migraciones existentes
