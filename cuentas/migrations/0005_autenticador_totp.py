import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('cuentas', '0004_usuario_otp_codigootp')]
    operations = [migrations.CreateModel(name='AutenticadorTOTP', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('activo', models.BooleanField(default=False)),
        ('secreto_cifrado', models.CharField(max_length=512, null=True)),
        ('pendiente_cifrado', models.CharField(max_length=512, null=True)),
        ('pendiente_hasta', models.DateTimeField(null=True)),
        ('pendiente_firma', models.CharField(max_length=64, null=True)),
        ('ultimo_paso', models.BigIntegerField(default=-1)),
        ('errores', models.PositiveSmallIntegerField(default=0)),
        ('bloqueo_hasta', models.DateTimeField(null=True)),
        ('usuario', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
    ], options={'db_table': 'AUTENTICADOR_TOTP', 'constraints': [models.CheckConstraint(condition=models.Q(errores__lte=5), name='totp_errores_ck')]})]
