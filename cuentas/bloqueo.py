"""Bloqueo compartido por los workers: metadatos de autenticación en Oracle."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db import transaction
from django.dispatch import receiver
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables


class BackendConBloqueo(ModelBackend):
    def user_can_authenticate(self, user):
        return super().user_can_authenticate(user) and not user.esta_bloqueado()

    def get_user(self, user_id):
        # La cabecera muestra el corredor en cada página; se trae con la cuenta para no sumar una consulta.
        model = get_user_model()
        try:
            user = model.objects.select_related("corredor").get(pk=user_id)
        except model.DoesNotExist:
            return None
        return user if self.user_can_authenticate(user) else None


@receiver(user_login_failed, dispatch_uid="nuam.login.fallido")
@sensitive_variables()
def registrar_fallo(sender, credentials, **kwargs):
    username = (credentials or {}).get("username")
    if not isinstance(username, str) or not username or len(username) > 150:
        return
    model = get_user_model()
    with transaction.atomic(using="default"):
        try:
            user = model.objects.using("default").select_for_update().get(username=username)
        except model.DoesNotExist:
            return
        if not user.is_active or user.esta_bloqueado():
            return
        user.intentos_fallidos += 1
        if user.intentos_fallidos >= settings.LOGIN_MAX_INTENTOS:
            user.bloqueado_hasta = timezone.now() + timedelta(minutes=settings.LOGIN_BLOQUEO_MINUTOS)
            user.intentos_fallidos = 0
            user.version_acceso += 1
        user.save(using="default", update_fields=["intentos_fallidos", "bloqueado_hasta", "version_acceso"])


@receiver(user_logged_in, dispatch_uid="nuam.login.correcto")
def limpiar_fallos(sender, user, **kwargs):
    if user.intentos_fallidos or user.bloqueado_hasta:
        type(user).objects.using("default").filter(pk=user.pk).update(intentos_fallidos=0, bloqueado_hasta=None)
        user.intentos_fallidos, user.bloqueado_hasta = 0, None
