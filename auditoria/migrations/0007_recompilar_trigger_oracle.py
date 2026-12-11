from django.db import migrations


def comprobar_compilacion(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT OBJECT_NAME FROM USER_OBJECTS WHERE OBJECT_TYPE='TRIGGER' "
                       "AND OBJECT_NAME IN ('LOG_OPERACION_INMUTABLE','CALIFICACION_BOLSA_IMMUT',"
                       "'FACTOR_BOLSA_IMMUT') AND STATUS <> 'VALID'")
        if cursor.fetchone():
            raise RuntimeError("Hay un trigger de protección Oracle sin compilar.")


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("auditoria", "0006_remove_logoperacion_log_carga_fila_ck_and_more"),
                    ("calificaciones", "0006_fuente_bolsa_inmutable")]
    operations = [
        # Django Oracle retira el último terminador. END;/ conserva END; al driver.
        migrations.RunSQL(sql=["""CREATE OR REPLACE TRIGGER LOG_OPERACION_INMUTABLE
            BEFORE UPDATE OR DELETE ON LOG_OPERACION
            BEGIN
                RAISE_APPLICATION_ERROR(-20001, 'La auditoria solo admite INSERT');
            END;/"""], reverse_sql=migrations.RunSQL.noop),
        migrations.RunPython(comprobar_compilacion, migrations.RunPython.noop),
    ]
