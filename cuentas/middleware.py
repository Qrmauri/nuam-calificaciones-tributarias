from django.contrib.auth import logout
from django.core.exceptions import PermissionDenied

from cuentas.access import contexto_de_sesion
from cuentas.models import Corredor


class ContextoCorredorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.contexto_acceso = None
        request.corredor_contexto = None
        if request.user.is_authenticated:
            try:
                request.contexto_acceso = contexto_de_sesion(request)
                if request.contexto_acceso.rol == "ADMIN" and request.contexto_acceso.corredor_id is not None:
                    try:
                        request.corredor_contexto = Corredor.objects.get(pk=request.contexto_acceso.corredor_id)
                    except Corredor.DoesNotExist:
                        request.session["corredor_id"] = None
                        request.contexto_acceso = contexto_de_sesion(request)
            except PermissionDenied:
                # Cambios de corredor invalidan la sesión anterior en vez de reutilizarla.
                logout(request)
                raise
        return self.get_response(request)
