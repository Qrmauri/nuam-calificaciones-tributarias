from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.urls import Resolver404, resolve, reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from cuentas.access import (
    CORREDOR_SESSION_KEY,
    Accion,
    contexto_de_sesion,
    corredor_de_sesion,
)
from cuentas.forms import IngresoForm
from cuentas.models import Corredor

# Pantallas que solo aceptan el envío de un formulario: no se pueden abrir después de ingresar.
RUTAS_SOLO_POST = frozenset({
    "calificaciones:ajustar-ingreso", "calificaciones:ajustar-modificacion",
    "calificaciones:confirmar", "calificaciones:confirmar-modificacion",
    "cargas:confirmar", "cargas:cancelar",
})
# GESTIONAR_FUENTES no se muestra: solo existe como comando, sin pantalla.
DESCRIPCION_PERMISOS = {
    Accion.CONSULTAR: "Consultar calificaciones y cargas",
    Accion.INGRESAR: "Ingresar calificaciones manualmente",
    Accion.CARGAR: "Cargar archivos CSV",
    Accion.MODIFICAR: "Modificar calificaciones",
    Accion.ANULAR: "Anular y reactivar calificaciones",
    Accion.HISTORICO: "Ver el historial de una calificación",
    Accion.LOG_LOCAL: "Ver la auditoría de tu corredor",
    Accion.LOG_GLOBAL: "Ver la auditoría de todo el sistema",
    Accion.SELECCIONAR_CORREDOR: "Elegir el corredor en el que trabajas",
    Accion.GESTIONAR_USUARIOS: "Crear y editar cuentas de usuario",
    Accion.GESTIONAR_CORREDORES: "Crear y renombrar corredores",
    Accion.GESTIONAR_CATALOGO: "Editar los conceptos del catálogo",
}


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

    def get_success_url(self):
        destino = super().get_success_url()
        try:
            ruta = resolve(urlsplit(destino).path)
        except Resolver404:
            return destino
        if ruta.view_name not in RUTAS_SOLO_POST:
            return destino
        messages.warning(self.request, "Tu sesión había terminado y la operación no se confirmó. Vuelve a hacerla.")
        return reverse(f"{ruta.namespace}:listado")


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
        {"corredor": corredor,
         "permisos": [texto for accion, texto in DESCRIPCION_PERMISOS.items() if contexto.permite(accion)]},
    )


@login_required
@require_GET
@never_cache
def mi_corredor(request):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CONSULTAR)
    corredor = Corredor.objects.get(pk=corredor_de_sesion(request))
    return JsonResponse({"id": corredor.pk, "nombre": corredor.nombre})
