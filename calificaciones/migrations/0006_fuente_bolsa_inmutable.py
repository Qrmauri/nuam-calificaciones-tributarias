from django.db import migrations


def comprobar_triggers(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT NAME FROM USER_ERRORS WHERE TYPE='TRIGGER' AND NAME IN "
                       "('CALIFICACION_BOLSA_IMMUT', 'FACTOR_BOLSA_IMMUT')")
        if cursor.fetchone():
            raise RuntimeError("Oracle no pudo compilar los triggers de protección de Bolsa.")


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("calificaciones", "0005_remove_calificacion_calif_secuencia_ck_and_more")]
    operations = [
        migrations.RunSQL(sql=["""CREATE OR REPLACE TRIGGER CALIFICACION_BOLSA_IMMUT
            BEFORE UPDATE OR DELETE ON CALIFICACION FOR EACH ROW
            BEGIN
                IF :OLD.ORIGEN = 'SISTEMA' THEN
                    RAISE_APPLICATION_ERROR(-20002, 'La fuente Bolsa es de solo lectura');
                END IF;
            END;/"""], reverse_sql=["DROP TRIGGER CALIFICACION_BOLSA_IMMUT"]),
        migrations.RunSQL(sql=["""CREATE OR REPLACE TRIGGER FACTOR_BOLSA_IMMUT
            BEFORE UPDATE OR DELETE ON FACTOR_CALIFICACION FOR EACH ROW
            DECLARE v_origen VARCHAR2(8);
            BEGIN
                SELECT ORIGEN INTO v_origen FROM CALIFICACION WHERE ID=:OLD.CALIFICACION_ID;
                IF v_origen = 'SISTEMA' THEN
                    RAISE_APPLICATION_ERROR(-20002, 'Los factores de Bolsa son de solo lectura');
                END IF;
                IF UPDATING THEN
                    SELECT ORIGEN INTO v_origen FROM CALIFICACION WHERE ID=:NEW.CALIFICACION_ID;
                    IF v_origen = 'SISTEMA' THEN
                        RAISE_APPLICATION_ERROR(-20002, 'Los factores de Bolsa son de solo lectura');
                    END IF;
                END IF;
            END;/"""], reverse_sql=["DROP TRIGGER FACTOR_BOLSA_IMMUT"]),
        migrations.RunPython(comprobar_triggers, migrations.RunPython.noop),
    ]
