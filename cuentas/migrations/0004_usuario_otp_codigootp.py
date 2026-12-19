import django.db.models.deletion
from django.db import migrations, models


def invalidar_administradores(apps, schema_editor):
    # Las sesiones ADMIN anteriores a OTP no deben seguir autenticadas tras desplegar.
    apps.get_model("cuentas", "Usuario").objects.using(schema_editor.connection.alias).filter(
        rol="ADMIN").update(version_acceso=models.F("version_acceso") + 1)


class Migration(migrations.Migration):
    dependencies = [("cuentas", "0003_usuario_bloqueado_hasta_usuario_intentos_fallidos")]
    operations = [
        migrations.AddField(model_name="usuario", name="otp_habilitado", field=models.BooleanField(default=False)),
        migrations.CreateModel(name="CodigoOTP", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("identificador", models.UUIDField(unique=True)),
            ("codigo_hash", models.CharField(max_length=128)),
            ("firma_acceso", models.CharField(max_length=64)),
            ("destinatario", models.EmailField(max_length=254)),
            ("creado", models.DateTimeField()),
            ("intentos", models.PositiveSmallIntegerField(default=0)),
            ("usado", models.BooleanField(default=False)),
            ("entregado", models.BooleanField(default=False)),
            ("usuario", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,
                related_name="codigo_otp", to="cuentas.usuario")),
        ], options={"db_table": "CODIGO_OTP", "constraints": [
            models.CheckConstraint(condition=models.Q(intentos__lte=5), name="otp_intentos_ck")]}),
        migrations.RunPython(invalidar_administradores, migrations.RunPython.noop),
    ]
