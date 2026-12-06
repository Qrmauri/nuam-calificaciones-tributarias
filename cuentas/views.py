from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from cuentas.access import (
    CORREDOR_SESSION_KEY,
    PERMISOS,
    Accion,
    contexto_de_sesion,
    corredor_de_sesion,
)
from cuentas.forms import IngresoForm
from cuentas.models import Corredor


class IngresoView(LoginView):
    template_name = "cuentas/ingreso.html"
    authentication_form = IngresoForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        auth_login(self.request, user)
        # Exclusivamente desde la cuenta autenticada. No se lee GET/POST/cookies extra.
        self.request.session[CORREDOR_SESSION_KEY] = user.corredor_id
        return HttpResponseRedirect(self.get_success_url())


@login_required
@require_GET
@never_cache
def cuenta(request):
    contexto = contexto_de_sesion(request)
    corredor = None
    if contexto.corredor_id is not None:
        corredor = Corredor.objects.get(pk=contexto.corredor_id)
    return render(
        request,
        "cuentas/cuenta.html",
        {"corredor": corredor, "acciones": sorted(PERMISOS[contexto.rol])},
    )


@login_required
@require_GET
@never_cache
def mi_corredor(request):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CONSULTAR)
    corredor = Corredor.objects.get(pk=corredor_de_sesion(request))
    return JsonResponse({"id": corredor.pk, "nombre": corredor.nombre})
