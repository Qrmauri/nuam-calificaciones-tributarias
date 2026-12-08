from functools import wraps
from urllib.parse import urlencode

from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from cuentas.access import contexto_de_sesion


def requiere_corredor(destino):
    def decorar(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            contexto = contexto_de_sesion(request)
            if contexto.rol == "ADMIN" and contexto.corredor_id is None:
                if request.method == "GET":
                    return redirect(reverse("cuentas:seleccionar-corredor") + "?" + urlencode({"destino": destino}))
                raise PermissionDenied("Selecciona un corredor antes de enviar esta operación.")
            return view(request, *args, **kwargs)
        return wrapper
    return decorar
