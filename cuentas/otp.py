"""OTP por correo. Nunca establece una sesión autenticada ni registra códigos."""
import secrets
from datetime import timedelta
from smtplib import SMTPException
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.debug import sensitive_variables

from cuentas.models import CodigoOTP, Usuario

PENDIENTE = "otp_pendiente"
DESTINO = "otp_destino"
DURACION = timedelta(minutes=10)
ESPERA = timedelta(seconds=60)
ERROR_ENVIO = "No pudimos completar la verificación. Espera un minuto y vuelve a intentarlo. Si continúa, contacta al administrador."
ERROR_CODIGO = "Código inválido o vencido. Solicita uno nuevo o vuelve a iniciar sesión."


class OTPNoDisponible(Exception):
    pass


def _cuenta_valida(user):
    if not user.is_active or user.esta_bloqueado() or not user.requiere_otp:
        return False
    try:
        user.clean()
        validate_email(user.email)
    except ValidationError:
        return False
    return True


def _vigente(user, otp, identificador, now):
    return (str(otp.identificador) == str(identificador)
            and now < otp.creado + DURACION
            and constant_time_compare(otp.firma_acceso, user.get_session_auth_hash())
            and otp.destinatario == user.email and _cuenta_valida(user))


@sensitive_variables()
def emitir(user, identificador=None):
    """Reserva bajo bloqueo; envía fuera de la transacción; solo habilita lo entregado.

    Sin identificador exige la cuenta previamente autenticada por contraseña.
    Con identificador solo permite reenviar el desafío de esa sesión pendiente.
    """
    now = timezone.now()
    with transaction.atomic():
        actual = Usuario.objects.select_for_update().get(pk=user.pk)
        if not _cuenta_valida(actual) or not constant_time_compare(
                actual.get_session_auth_hash(), user.get_session_auth_hash()):
            raise OTPNoDisponible
        previo = CodigoOTP.objects.filter(usuario=actual).first()
        if identificador is not None and (previo is None or not _vigente(actual, previo, identificador, now)):
            raise OTPNoDisponible
        if previo is not None and now < previo.creado + ESPERA:
            raise OTPNoDisponible
        codigo = f"{secrets.randbelow(10**6):06d}"
        otp, _ = CodigoOTP.objects.update_or_create(usuario=actual, defaults={
            "identificador": uuid4(), "codigo_hash": make_password(codigo),
            "firma_acceso": actual.get_session_auth_hash(), "destinatario": actual.email,
            "creado": now, "intentos": 0, "usado": False, "entregado": False,
        })
    enviado = False
    try:
        # Consola/archivo no se permiten: convertirían el correo OTP en un log con secretos.
        permitido = settings.EMAIL_BACKEND in (
            "django.core.mail.backends.smtp.EmailBackend", "django.core.mail.backends.locmem.EmailBackend")
        if permitido and (settings.EMAIL_HOST or settings.EMAIL_BACKEND.endswith("locmem.EmailBackend")):
            enviado = send_mail("Tu código de acceso a nuam",
                f"Tu código de verificación es {codigo}. Vence en 10 minutos. No lo compartas.",
                settings.DEFAULT_FROM_EMAIL, [actual.email], fail_silently=False) == 1
    except (SMTPException, OSError, ValueError):
        # No incluir la excepción ni el contenido del correo en logs o respuestas.
        pass
    CodigoOTP.objects.filter(pk=otp.pk, identificador=otp.identificador).update(
        entregado=enviado, usado=not enviado)
    return {"usuario": actual.pk, "identificador": str(otp.identificador)}, enviado


def obtener_pendiente(datos):
    if not isinstance(datos, dict) or type(datos.get("usuario")) is not int:
        return None
    try:
        UUID(datos["identificador"])
        user = Usuario.objects.get(pk=datos["usuario"])
        otp = CodigoOTP.objects.get(usuario=user)
    except (KeyError, ValueError, TypeError, Usuario.DoesNotExist, CodigoOTP.DoesNotExist):
        return None
    if not _vigente(user, otp, datos["identificador"], timezone.now()):
        return None
    return user


@sensitive_variables()
def consumir(datos, codigo):
    """Un solo consumidor por cuenta, incluso entre workers y navegadores."""
    if not isinstance(datos, dict) or type(datos.get("usuario")) is not int:
        return None
    with transaction.atomic():
        try:
            user = Usuario.objects.select_for_update().get(pk=datos["usuario"])
            otp = CodigoOTP.objects.select_for_update().get(usuario=user)
        except (Usuario.DoesNotExist, CodigoOTP.DoesNotExist):
            return None
        if (not _vigente(user, otp, datos.get("identificador"), timezone.now())
                or otp.usado or not otp.entregado or otp.intentos >= 5):
            return None
        otp.intentos += 1
        formato = isinstance(codigo, str) and len(codigo) == 6 and codigo.isascii() and codigo.isdigit()
        correcto = formato and check_password(codigo, otp.codigo_hash)
        otp.usado = correcto or otp.intentos >= 5
        otp.save(update_fields=["intentos", "usado"])
        return user if correcto else None
