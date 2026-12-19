"""Autenticador TOTP: PyOTP, secretos cifrados y cambios auditados en Oracle."""
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pyotp
from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.debug import sensitive_variables

from auditoria.services import AuditoriaService
from cuentas.models import Usuario, CodigoOTP, AutenticadorTOTP

PENDIENTE = 'totp_desafio'
VERIFICADO = 'totp_verificado'
ERROR = 'No pudimos verificar el código. Revisa la hora del teléfono o espera antes de volver a intentar.'


def cifrador():
    return Fernet(Path(settings.TOTP_KEY_FILE).read_bytes().strip())


def habilitado(user):
    return AutenticadorTOTP.objects.filter(usuario_id=user.pk, activo=True).exists()


def bloqueado(record, now):
    return record.bloqueo_hasta is not None and now < record.bloqueo_hasta


def fallo(record, now):
    record.errores = min(record.errores + 1, 5)
    if record.errores == 5:
        record.bloqueo_hasta = now + timedelta(minutes=15)
    record.save(update_fields=['errores', 'bloqueo_hasta'])


@sensitive_variables()
def comprobar(record, token, ciphertext, now):
    if bloqueado(record, now):
        return None
    if record.bloqueo_hasta is not None:
        record.errores, record.bloqueo_hasta = 0, None
    paso = None
    if ciphertext and isinstance(token, str) and len(token) == 6 and token.isascii() and token.isdigit():
        totp = pyotp.TOTP(cifrador().decrypt(ciphertext.encode()).decode())
        # Ventana de un paso para el reloj; cada contador aceptado se consume una sola vez.
        for offset in (1, 0, -1):
            momento = now + timedelta(seconds=30 * offset)
            contador = totp.timecode(momento)
            if contador > record.ultimo_paso and totp.verify(token, for_time=momento):
                paso = contador
                break
    if paso is None:
        fallo(record, now)
    else:
        record.ultimo_paso, record.errores, record.bloqueo_hasta = paso, 0, None
        record.save(update_fields=['ultimo_paso', 'errores', 'bloqueo_hasta'])
    return paso


def _actor(pk, firma):
    user = Usuario.objects.select_for_update().get(pk=pk)
    if not user.is_active or user.esta_bloqueado() or not constant_time_compare(user.get_session_auth_hash(), firma):
        raise PermissionDenied('La cuenta cambió; vuelve a ingresar.')
    user.clean()
    return user


def auditar(user, origen):
    anterior = {'id': user.pk, 'usuario': user.username, 'version': user.version_acceso}
    user.version_acceso += 1
    user.save(update_fields=['version_acceso'])
    CodigoOTP.objects.filter(usuario=user).delete()
    AuditoriaService.registrar_administrativa(usuario_id=user.pk, entidad='USUARIO', objetivo_id=user.pk,
        operacion='ACTUALIZA_USUARIO', antes=anterior,
        despues={'id': user.pk, 'usuario': user.username, 'version': user.version_acceso, 'origen': origen})


@sensitive_variables()
def preparar(user, password):
    with transaction.atomic():
        actual = _actor(user.pk, user.get_session_auth_hash())
        record, _ = AutenticadorTOTP.objects.get_or_create(usuario=actual)
        now = timezone.now()
        if record.activo or bloqueado(record, now):
            return False
        if not actual.check_password(password):
            fallo(record, now)
            return False
        if record.pendiente_hasta and now < record.pendiente_hasta and record.pendiente_firma == actual.get_session_auth_hash():
            return True
        record.pendiente_cifrado = cifrador().encrypt(pyotp.random_base32().encode()).decode()
        record.ultimo_paso = -1
        record.pendiente_hasta = now + timedelta(minutes=10)
        record.pendiente_firma = actual.get_session_auth_hash()
        record.save()
        return True


@sensitive_variables()
def activar(user, token):
    with transaction.atomic():
        actual = _actor(user.pk, user.get_session_auth_hash())
        record = AutenticadorTOTP.objects.select_for_update().get(usuario=actual)
        now = timezone.now()
        if record.activo or not record.pendiente_hasta or now >= record.pendiente_hasta or record.pendiente_firma != actual.get_session_auth_hash():
            return None
        if comprobar(record, token, record.pendiente_cifrado, now) is None:
            return None
        record.activo, record.secreto_cifrado = True, record.pendiente_cifrado
        record.pendiente_cifrado = record.pendiente_hasta = record.pendiente_firma = None
        record.save()
        auditar(actual, 'TOTP_ACTIVADO')
        return actual


@sensitive_variables()
def iniciar(user):
    # No modifica el límite global al abrir otro navegador ni volver a escribir la contraseña.
    return {'usuario': user.pk, 'firma': user.get_session_auth_hash(),
            'hasta': (timezone.now() + timedelta(minutes=10)).timestamp(), 'nonce': str(uuid4())}


@sensitive_variables()
def verificar(datos, token):
    if not isinstance(datos, dict) or type(datos.get('usuario')) is not int or not isinstance(datos.get('hasta'), (int, float)):
        return None
    if timezone.now().timestamp() >= datos['hasta']:
        return None
    with transaction.atomic():
        try:
            user = _actor(datos['usuario'], datos.get('firma', ''))
            record = AutenticadorTOTP.objects.select_for_update().get(usuario=user, activo=True)
        except (Usuario.DoesNotExist, AutenticadorTOTP.DoesNotExist, PermissionDenied):
            return None
        if comprobar(record, token, record.secreto_cifrado, timezone.now()) is None:
            return None
        return user


@sensitive_variables()
def desactivar(user, password, token):
    with transaction.atomic():
        actual = _actor(user.pk, user.get_session_auth_hash())
        record = AutenticadorTOTP.objects.select_for_update().get(usuario=actual, activo=True)
        if not actual.check_password(password):
            if not bloqueado(record, timezone.now()):
                fallo(record, timezone.now())
            return None
        if comprobar(record, token, record.secreto_cifrado, timezone.now()) is None:
            return None
        record.activo = False
        record.secreto_cifrado = None
        record.save()
        auditar(actual, 'TOTP_DESACTIVADO')
        return actual
