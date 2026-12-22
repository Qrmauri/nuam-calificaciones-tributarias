from django.conf import settings
from django.db import migrations, models

from config.migraciones import CrearRestriccion, QuitarRestriccion


def comprobar_trigger(apps, schema_editor):
    """El log nunca queda sin protección: la 0003 dejó el trigger sin compilar y la 0007 lo reparó."""
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("ALTER TRIGGER LOG_OPERACION_INMUTABLE COMPILE")
        cursor.execute("SELECT STATUS FROM USER_OBJECTS WHERE OBJECT_TYPE='TRIGGER' "
                       "AND OBJECT_NAME='LOG_OPERACION_INMUTABLE'")
        fila = cursor.fetchone()
    if fila is None or fila[0] != "VALID":
        raise RuntimeError("El trigger que protege la auditoría no está compilado.")


def impedir_perdida(apps, schema_editor):
    """Oracle confirma cada DDL: comprobar antes de retirar las restricciones, no al reponerlas."""
    logs = apps.get_model("auditoria", "LogOperacion").objects.using(schema_editor.connection.alias)
    if logs.filter(operacion="REACTIVA_MANUAL").exists():
        raise RuntimeError("Hay reactivaciones en la auditoría. No se puede volver a la versión anterior.")


class Migration(migrations.Migration):

    dependencies = [
        ('auditoria', '0008_remove_logoperacion_log_carga_fila_ck_and_more'),
        ('calificaciones', '0006_fuente_bolsa_inmutable'),
        ('cargas', '0001_initial'),
        ('cuentas', '0003_usuario_bloqueado_hasta_usuario_intentos_fallidos'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # Al invertir, el orden también se invierte: impedir_perdida va primero y el trigger al final.
        migrations.RunPython(comprobar_trigger, comprobar_trigger, atomic=False),
        QuitarRestriccion(
            model_name='logoperacion',
            name='log_carga_fila_ck',
        ),
        QuitarRestriccion(
            model_name='logoperacion',
            name='log_entidad_ck',
        ),
        migrations.AlterField(
            model_name='logoperacion',
            name='operacion',
            field=models.CharField(choices=[('ALTA_MANUAL', 'Alta manual'), ('ALTA_CSV', 'Alta por archivo'), ('ACTUALIZA_CSV', 'Actualización por archivo'), ('MODIFICA_MANUAL', 'Modificación manual'), ('ANULA_MANUAL', 'Anulación manual'), ('REACTIVA_MANUAL', 'Reactivación manual'), ('ALTA_BOLSA', 'Ingreso de fuente Bolsa'), ('ACTUALIZA_CATALOGO', 'Cambio de concepto del catálogo'), ('ALTA_USUARIO', 'Creación de usuario'), ('ACTUALIZA_USUARIO', 'Cambio de usuario o permisos'), ('CLAVE_USUARIO', 'Restablecimiento de contraseña'), ('ALTA_CORREDOR', 'Creación de corredor'), ('ACTUALIZA_CORREDOR', 'Cambio de corredor'), ('CONTEXTO_ADMIN', 'Selección de corredor de operación')], default='ALTA_MANUAL', max_length=24),
        ),
        CrearRestriccion(
            model_name='logoperacion',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('carga__isnull', True), ('fila_carga__isnull', True), ('operacion__in', ['ALTA_MANUAL', 'MODIFICA_MANUAL', 'ANULA_MANUAL', 'REACTIVA_MANUAL'])), models.Q(('carga__isnull', False), ('fila_carga__gte', 2), ('fila_carga__isnull', False), ('operacion__in', ['ALTA_CSV', 'ACTUALIZA_CSV'])), models.Q(('carga__isnull', True), ('entidad__in', ['USUARIO', 'CORREDOR', 'CONTEXTO', 'BOLSA', 'CATALOGO']), ('fila_carga__isnull', True)), _connector='OR'), name='log_carga_fila_ck'),
        ),
        CrearRestriccion(
            model_name='logoperacion',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('calificacion__isnull', False), ('corredor__isnull', False), ('entidad', 'CALIFICACION'), ('objetivo_id__isnull', True), ('operacion__in', ['ALTA_MANUAL', 'ALTA_CSV', 'ACTUALIZA_CSV', 'MODIFICA_MANUAL', 'ANULA_MANUAL', 'REACTIVA_MANUAL'])), models.Q(('calificacion__isnull', False), ('corredor__isnull', True), ('entidad', 'BOLSA'), ('objetivo_id__isnull', True), ('operacion', 'ALTA_BOLSA')), models.Q(('calificacion__isnull', True), ('corredor__isnull', True), ('entidad', 'CATALOGO'), ('objetivo_id__isnull', False), ('operacion', 'ACTUALIZA_CATALOGO')), models.Q(('calificacion__isnull', True), ('corredor__isnull', True), ('entidad', 'USUARIO'), ('objetivo_id__isnull', False), ('operacion__in', ['ALTA_USUARIO', 'ACTUALIZA_USUARIO', 'CLAVE_USUARIO'])), models.Q(('calificacion__isnull', True), ('corredor__isnull', True), ('entidad', 'CORREDOR'), ('objetivo_id__isnull', False), ('operacion__in', ['ALTA_CORREDOR', 'ACTUALIZA_CORREDOR'])), models.Q(('calificacion__isnull', True), ('corredor__isnull', True), ('entidad', 'CONTEXTO'), ('objetivo_id__isnull', False), ('operacion', 'CONTEXTO_ADMIN')), _connector='OR'), name='log_entidad_ck'),
        ),
        migrations.RunPython(comprobar_trigger, impedir_perdida, atomic=False),
    ]
