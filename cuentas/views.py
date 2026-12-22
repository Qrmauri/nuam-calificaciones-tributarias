from urllib.parse import urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import redirect, render
from django.db import DatabaseError
from django.urls import Resolver404, resolve, reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.utils.http import url_has_allowed_host_and_scheme

from cuentas.access import (
    CORREDOR_SESSION_KEY,
    Accion,
    contexto_de_sesion,
    corredor_de_sesion,
)
from cuentas.forms import CodigoOTPForm, IngresoForm
from cuentas.models import Corredor
from cuentas import otp

# Pantallas que solo aceptan el envío de un formulario: no se pueden abrir después de ingresar.
RUTAS_SOLO_POST = frozenset({
    "calificaciones:ajustar-ingreso", "calificaciones:ajustar-modificacion",
    "calificaciones:confirmar", "calificaciones:confirmar-modificacion",
    "cargas:confirmar", "cargas:cancelar",
    "cuentas:reenviar-otp",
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

    def get_context_data(self, **kwargs):
        # Aviso fijo, igual para cualquier usuario: no revela si la cuenta existe o está bloqueada.
        return super().get_context_data(max_intentos=settings.LOGIN_MAX_INTENTOS,
                                        bloqueo_minutos=settings.LOGIN_BLOQUEO_MINUTOS, **kwargs)

    @sensitive_variables()
    def form_valid(self, form):
        user = form.get_user()
        if user.requiere_otp:
            # No hay login(), permisos ni contexto operativo hasta consumir el OTP.
            self.request.session.flush()
            try:
                pendiente, enviado = otp.emitir(user)
            except (otp.OTPNoDisponible, DatabaseError):
                form.add_error(None, otp.ERROR_ENVIO)
                return self.form_invalid(form)
            self.request.session[otp.PENDIENTE] = pendiente
            self.request.session[otp.DESTINO] = self.get_success_url()
            if not enviado:
                messages.error(self.request, otp.ERROR_ENVIO)
            return redirect("cuentas:verificar-otp")
        auth_login(self.request, user)
        self.request.session.pop(otp.PENDIENTE, None)
        self.request.session.pop(otp.DESTINO, None)
        # Exclusivamente desde la cuenta autenticada. No se lee GET/POST/cookies extra.
        self.request.session[CORREDOR_SESSION_KEY] = user.corredor_id
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        destino = super().get_success_url()
        try:
            ruta = resolve(urlsplit(destino).path)
        except Resolver404:
            return destino
        if ruta.view_name in {"cuentas:verificar-otp", "cuentas:reenviar-otp", "cuentas:ingresar"}:
            return reverse("cuentas:cuenta")
        if ruta.view_name not in RUTAS_SOLO_POST:
            return destino
        messages.warning(self.request, "Tu sesión había terminado y la operación no se confirmó. Vuelve a hacerla.")
        return reverse(f"{ruta.namespace}:listado")


def _limpiar_otp(request):
    request.session.pop(otp.PENDIENTE, None)
    request.session.pop(otp.DESTINO, None)


def _pantalla_otp(request, form, status=200):
    return render(request, "cuentas/otp.html", {"form": form}, status=status)


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("codigo")
@sensitive_variables()
def verificar_otp(request):
    if request.user.is_authenticated:
        return redirect("cuentas:cuenta")
    datos = request.session.get(otp.PENDIENTE)
    try:
        pendiente = otp.obtener_pendiente(datos)
    except DatabaseError:
        pendiente = None
    if pendiente is None:
        _limpiar_otp(request)
        return redirect("cuentas:ingresar")
    form = CodigoOTPForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        try:
            user = otp.consumir(datos, request.POST.get("codigo", ""))
        except DatabaseError:
            user = None
        if user is not None:
            destino = request.session.get(otp.DESTINO, reverse("cuentas:cuenta"))
            _limpiar_otp(request)
            auth_login(request, user, backend="cuentas.bloqueo.BackendConBloqueo")
            request.session[CORREDOR_SESSION_KEY] = user.corredor_id
            if not url_has_allowed_host_and_scheme(destino, {request.get_host()}, require_https=request.is_secure()):
                destino = reverse("cuentas:cuenta")
            return HttpResponseRedirect(destino)
        form.is_valid()
        form.add_error(None, otp.ERROR_CODIGO)
    return _pantalla_otp(request, form)


@never_cache
@require_POST
@sensitive_variables()
def reenviar_otp(request):
    if request.user.is_authenticated:
        return redirect("cuentas:cuenta")
    datos = request.session.get(otp.PENDIENTE)
    try:
        user = otp.obtener_pendiente(datos)
        if user is None:
            _limpiar_otp(request)
            return redirect("cuentas:ingresar")
        pendiente, enviado = otp.emitir(user, datos["identificador"])
    except (otp.OTPNoDisponible, DatabaseError):
        messages.error(request, otp.ERROR_ENVIO)
        return _pantalla_otp(request, CodigoOTPForm(), status=429)
    request.session[otp.PENDIENTE] = pendiente
    if enviado:
        messages.success(request, "Enviamos un nuevo código. Usa el último recibido.")
    else:
        messages.error(request, otp.ERROR_ENVIO)
    return redirect("cuentas:verificar-otp")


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
