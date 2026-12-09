"""Bloqueo temporal tras intentos fallidos. Se guarda en la base (Oracle), no en
caché, para que valga igual en todos los workers de gunicorn."""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db.models import F
from django.dispatch import receiver
from django.utils import timezone


class BackendConBloqueo(ModelBackend):
    def user_can_authenticate(self, user):
        return super().user_can_authenticate(user) and not user.esta_bloqueado()


@receiver(user_login_failed)
def registrar_fallo(sender, credentials, **kwargs):
    username = (credentials or {}).get("username")
    if not username:
        return
    Usuario = get_user_model()
    Usuario.objects.filter(username=username).update(intentos_fallidos=F("intentos_fallidos") + 1)
    usuario = Usuario.objects.filter(username=username).only("intentos_fallidos").first()
    if usuario and usuario.intentos_fallidos >= settings.LOGIN_MAX_INTENTOS:
        Usuario.objects.filter(pk=usuario.pk).update(
            bloqueado_hasta=timezone.now() + timedelta(minutes=settings.LOGIN_BLOQUEO_MINUTOS),
            intentos_fallidos=0,
        )


@receiver(user_logged_in)
def limpiar_fallos(sender, user, **kwargs):
    if user.intentos_fallidos or user.bloqueado_hasta:
        type(user).objects.filter(pk=user.pk).update(intentos_fallidos=0, bloqueado_hasta=None)
