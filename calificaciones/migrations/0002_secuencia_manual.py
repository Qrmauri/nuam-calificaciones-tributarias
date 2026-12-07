from django.db import migrations


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("calificaciones", "0001_initial")]
    operations = [migrations.RunSQL(
        sql=["CREATE SEQUENCE CALIFICACION_MANUAL_SEQ START WITH 10001 INCREMENT BY 1 MAXVALUE 9999999999 NOCYCLE"],
        reverse_sql=["DROP SEQUENCE CALIFICACION_MANUAL_SEQ"],
    )]
