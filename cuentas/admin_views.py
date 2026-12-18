from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError, IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_GET, require_http_methods

from cuentas import admin_services as servicio
from cuentas.access import Accion, contexto_de_sesion
from cuentas.admin_forms import (DESTINOS, CorredorAdminForm, RestablecerClaveForm,
                                SeleccionarCorredorForm, UsuarioAdminForm)
from cuentas.models import Corredor, Usuario


def _error(form, error):
    if isinstance(error, ValidationError):
        form.add_error(None, " ".join(error.messages))
        return 200
    if isinstance(error, IntegrityError):
        form.add_error(None, "No se pudo guardar: el registro existe o cambió. Revisa sus datos.")
        return 409
    form.add_error(None, "Oracle no pudo confirmar el cambio y su auditoría. Inténtalo nuevamente.")
    return 503


@login_required
@require_GET
@never_cache
def administracion(request):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_USUARIOS)
    return render(request, "cuentas/administracion.html", {
        "usuarios": Usuario.objects.count(), "activos": Usuario.objects.filter(is_active=True).count(),
        "corredores": Corredor.objects.count()})


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
def seleccionar_corredor(request):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.SELECCIONAR_CORREDOR)
    destino = request.GET.get("destino", "calificaciones:listado")
    if destino not in dict(DESTINOS):
        destino = "calificaciones:listado"
    form = SeleccionarCorredorForm(request.POST if request.method == "POST" else None, initial={
        "corredor": contexto.corredor_id, "destino": destino,
        "token": servicio.token_formulario(request, "seleccionar")})
    status = 200
    if request.method == "POST" and form.is_valid():
        corredor = form.cleaned_data["corredor"]
        try:
            servicio.seleccionar_corredor(request, corredor.pk if corredor else None, form.cleaned_data["token"])
        except (ValidationError, DatabaseError) as error:
            status = _error(form, error)
        else:
            messages.success(request, "Contexto de operación actualizado.")
            return redirect(form.cleaned_data["destino"] if corredor else "cuentas:administracion")
    return render(request, "cuentas/admin_form.html", {"form": form, "titulo": "Seleccionar corredor",
        "ayuda": "El corredor elegido se guarda en tu sesión y se audita. Las operaciones tributarias usarán ese contexto.",
        "boton": "Confirmar contexto"}, status=status)


@login_required
@require_GET
@never_cache
def usuarios(request):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_USUARIOS)
    pagina = Paginator(Usuario.objects.select_related("corredor").order_by("username", "pk"), 20).get_page(request.GET.get("page"))
    return render(request, "cuentas/usuarios.html", {"pagina": pagina})


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@sensitive_post_parameters("password1", "password2")
@sensitive_variables()
def usuario_form(request, pk=None):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_USUARIOS)
    user = get_object_or_404(Usuario.objects.select_related("corredor"), pk=pk) if pk else None
    accion = "usuario_editar" if user else "usuario_nuevo"
    inicial = {"token": servicio.token_formulario(request, accion, user)}
    if user:
        inicial.update(username=user.username, rol=user.rol, is_active=user.is_active,
                       first_name=user.first_name, email=user.email, otp_habilitado=user.otp_habilitado)
    form = UsuarioAdminForm(request.POST if request.method == "POST" else None, initial=inicial, crear=user is None)
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            if user:
                resultado, cambiado = servicio.editar_usuario(request, user.pk, form.cleaned_data, form.cleaned_data["token"])
                if cambiado and resultado.pk == request.user.pk:
                    update_session_auth_hash(request, resultado)
            else:
                servicio.crear_usuario(request, form.cleaned_data, form.cleaned_data["token"])
        except (ValidationError, DatabaseError) as error:
            status = _error(form, error)
        else:
            messages.success(request, "Cuenta guardada. Los cambios de acceso invalidan las sesiones anteriores.")
            return redirect("cuentas:usuarios")
    ayuda = "OPERADOR y REVISION nuevos se asignan al corredor activo. ADMIN administra el sistema completo."
    if user:
        ayuda = f"Corredor actual: {user.corredor.nombre if user.corredor_id else 'Global'}. Para trasladar la cuenta, selecciona el nuevo corredor y marca la asignación."
    return render(request, "cuentas/admin_form.html", {"form": form, "titulo": "Editar usuario" if user else "Crear usuario",
        "ayuda": ayuda, "boton": "Guardar cuenta"}, status=status)


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@sensitive_post_parameters("password1", "password2")
@sensitive_variables()
def usuario_clave(request, pk):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_USUARIOS)
    user = get_object_or_404(Usuario, pk=pk)
    form = RestablecerClaveForm(request.POST if request.method == "POST" else None, initial={
        "token": servicio.token_formulario(request, "usuario_clave", user)})
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            resultado = servicio.restablecer_clave(request, user.pk, form.cleaned_data["password1"],
                                                  form.cleaned_data["password2"], form.cleaned_data["token"])
            if resultado.pk == request.user.pk:
                update_session_auth_hash(request, resultado)
        except (ValidationError, DatabaseError) as error:
            status = _error(form, error)
        else:
            messages.success(request, "Contraseña restablecida. Las sesiones anteriores de la cuenta fueron invalidadas.")
            return redirect("cuentas:usuarios")
    return render(request, "cuentas/admin_form.html", {"form": form, "titulo": f"Restablecer contraseña: {user.username}",
        "ayuda": "Usa una contraseña única y difícil de adivinar. Se aplican las validaciones de Django y la contraseña no se incluye en el log.",
        "boton": "Restablecer contraseña"}, status=status)


@login_required
@require_GET
@never_cache
def corredores(request):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_CORREDORES)
    pagina = Paginator(Corredor.objects.order_by("nombre", "pk"), 20).get_page(request.GET.get("page"))
    return render(request, "cuentas/corredores.html", {"pagina": pagina})


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
def corredor_form(request, pk=None):
    contexto_de_sesion(request).exigir(Accion.GESTIONAR_CORREDORES)
    corredor = get_object_or_404(Corredor, pk=pk) if pk else None
    form = CorredorAdminForm(request.POST if request.method == "POST" else None, initial={
        "nombre": corredor.nombre if corredor else "", "token": servicio.token_formulario(
            request, "corredor_editar" if corredor else "corredor_nuevo", corredor)})
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            servicio.guardar_corredor(request, form.cleaned_data["nombre"], form.cleaned_data["token"], pk)
        except (ValidationError, DatabaseError) as error:
            status = _error(form, error)
        else:
            messages.success(request, "Corredor guardado con su auditoría.")
            return redirect("cuentas:corredores")
    return render(request, "cuentas/admin_form.html", {"form": form, "titulo": "Editar corredor" if corredor else "Crear corredor",
        "ayuda": "Se conserva la identidad del corredor y su historial al cambiar el nombre.", "boton": "Guardar corredor"}, status=status)
