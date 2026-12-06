from django.contrib.auth import logout
from django.core.exceptions import PermissionDenied

from cuentas.access import contexto_de_sesion


class ContextoCorredorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.contexto_acceso = None
        if request.user.is_authenticated:
            try:
                request.contexto_acceso = contexto_de_sesion(request)
            except PermissionDenied:
                # Cambios de corredor invalidan la sesión anterior en vez de reutilizarla.
                logout(request)
                raise
        return self.get_response(request)
