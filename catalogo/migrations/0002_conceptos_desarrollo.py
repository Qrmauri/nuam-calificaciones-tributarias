from django.db import migrations

CONCEPTOS_INICIALES = ((8, 'Renta afecta con crédito IDPC generado desde el 01.01.2017'), (9, 'Renta afecta con crédito IDPC acumulado hasta el 31.12.2016'), (10, 'Renta con derecho a crédito por pago de IDPC voluntario'), (11, 'Renta afecta sin derecho a crédito'), (12, 'Rentas RAP y diferencia inicial de sociedad acogida al ex art. 14 ter A'), (13, 'Otras rentas percibidas sin prioridad en el orden de imputación'), (14, 'Exceso de distribuciones desproporcionadas, N.º 9 del art. 14 A'), (15, 'Utilidades afectadas con ISFUT, Ley 20.780'), (16, 'Rentas hasta el 31.12.1983 y/o utilidades con ISFUT, Ley 21.210'), (17, 'Rentas exentas de IGC, art. 11 Ley 18.401, afectas a IA'), (18, 'Rentas exentas de IGC y/o IA'), (19, 'Ingresos no constitutivos de renta'), (20, 'Desde 2017, renta afecta, sin restitución hasta 2019, sin devolución'), (21, 'Desde 2017, renta afecta, sin restitución hasta 2019, con devolución'), (22, 'Desde 2017, renta afecta, sin restitución desde 2020, sin devolución'), (23, 'Desde 2017, renta afecta, sin restitución desde 2020, con devolución'), (24, 'Desde 2017, renta afecta, con restitución, sin devolución'), (25, 'Desde 2017, renta afecta, con restitución, con devolución'), (26, 'Desde 2017, renta exenta, con restitución, sin devolución'), (27, 'Desde 2017, renta exenta, con restitución, con devolución'), (28, 'Crédito por impuestos soportados en el extranjero IPE, desde 2017'), (29, 'Hasta 2016, renta afecta, sin devolución'), (30, 'Hasta 2016, renta afecta, con devolución'), (31, 'Hasta 2016, renta exenta, sin devolución'), (32, 'Hasta 2016, renta exenta, con devolución'), (33, 'Crédito IPE acumulado hasta 2016'), (34, 'Crédito por impuesto de tasa adicional, ex art. 21 LIR'), (35, 'Tasa efectiva del crédito FUT TEF'), (36, 'Tasa efectiva del crédito FUNT TEX'), (37, 'Devolución de capital, art. 17 N.º 7 LIR'))


def inicializar(apps, schema_editor):
    Factor = apps.get_model("catalogo", "Factor")
    for numero, concepto in CONCEPTOS_INICIALES:
        Factor.objects.using(schema_editor.connection.alias).get_or_create(numero=numero, defaults={"concepto": concepto})


class Migration(migrations.Migration):
    dependencies = [("catalogo", "0001_initial")]
    operations = [migrations.RunPython(inicializar, migrations.RunPython.noop)]
