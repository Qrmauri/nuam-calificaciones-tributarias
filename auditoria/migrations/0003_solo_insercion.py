from django.db import migrations


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("auditoria", "0002_initial")]
    operations = [migrations.RunSQL(
        sql=["""CREATE OR REPLACE TRIGGER LOG_OPERACION_INMUTABLE
               BEFORE UPDATE OR DELETE ON LOG_OPERACION
               BEGIN
                   RAISE_APPLICATION_ERROR(-20001, 'La auditoria solo admite INSERT');
               END;"""],
        reverse_sql=["DROP TRIGGER LOG_OPERACION_INMUTABLE"],
    )]
