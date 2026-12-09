"""Carga los factores 8 a 37. Los conceptos homologados de la hoja 3.1 del HDU
no están en el informe: se dejan nombres provisionales que se editan en /admin/."""

from django.db import migrations


def crear_factores(apps, schema_editor):
    Factor = apps.get_model("catalogo", "Factor")
    for n in range(8, 38):
        Factor.objects.get_or_create(n_factor=n, defaults={"concepto": f"Factor {n} (homologación pendiente)"})


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0001_initial")]
    operations = [migrations.RunPython(crear_factores, migrations.RunPython.noop)]
