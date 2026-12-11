"""Evita aplicar migraciones compatibles con fases 1–5 al esquema alternativo de main."""
from django.core.management.base import CommandError
from django.db import connections
from django.db.models.signals import pre_migrate
from django.dispatch import receiver


def comprobar_esquema(using="default"):
    tablas = {nombre.upper() for nombre in connections[using].introspection.table_names()}
    if "CUENTAS_USUARIO" in tablas or "CALIFICACIONES_CALIFICACION" in tablas:
        raise CommandError("Se detectó el esquema alternativo de main. No se modificó: usa un esquema nuevo "
                           "o prepara una migración de datos; no reutilices ese volumen con estas migraciones.")


@receiver(pre_migrate, dispatch_uid="nuam.esquema.compatible")
def antes_de_migrar(sender, using, **kwargs):
    comprobar_esquema(using)
