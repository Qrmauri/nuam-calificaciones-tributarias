from django.db import migrations, models

from config.migraciones import CrearRestriccion


def revisar_datos(apps, schema_editor):
    """Explica el problema antes de que Oracle rechace la restricción con ORA-02293. No cambia datos."""
    cargas = apps.get_model("cargas", "Carga").objects.using(schema_editor.connection.alias)
    malas = cargas.filter(total_rechazadas__lt=models.F("rechazadas_validacion")).count()
    if malas:
        raise RuntimeError(f"Hay {malas} carga(s) con menos rechazos totales que rechazos en la revisión. "
                           "Revísalas antes de migrar; no se cambió nada.")


class Migration(migrations.Migration):

    dependencies = [("cargas", "0001_initial")]

    operations = [
        migrations.RunPython(revisar_datos, migrations.RunPython.noop, atomic=False),
        CrearRestriccion(
            model_name="carga",
            constraint=models.CheckConstraint(
                condition=models.Q(("total_rechazadas__gte", models.F("rechazadas_validacion"))),
                name="carga_rechazos_ck"),
        ),
    ]
