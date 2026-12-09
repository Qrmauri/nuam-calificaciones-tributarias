from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from urllib.parse import urlencode

from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from calificaciones import services
from calificaciones.forms import BusquedaForm, CalificacionForm, iniciales_desde, nombres_factores
from catalogo.models import NUMEROS_FACTOR
from cuentas.models import Permiso


@login_required
def inicio(request):
    if request.user.tiene_permiso(Permiso.CONSULTAR):
        return redirect("calificaciones:consulta")
    if request.user.tiene_permiso(Permiso.VER_LOG):
        return redirect("auditoria:log")
    raise PermissionDenied


@login_required
def consulta(request):
    """HU01/HU10: la grilla queda vacía hasta presionar Buscar (HU01 esc. 3)."""
    services.exigir(request.user, Permiso.CONSULTAR)
    form = BusquedaForm(request.GET or None)
    resultados = None
    if "buscar" in request.GET and form.is_valid():
        resultados = [
            {"c": c, "factores": _factores_ordenados(c)}
            for c in services.buscar(request.user, **form.cleaned_data)[:500]
        ]
    return render(
        request,
        "calificaciones/consulta.html",
        {"form": form, "resultados": resultados, "nombres": nombres_factores()},
    )


def _volver_a_grilla(calificacion):
    """Tras grabar, muestra la grilla filtrada donde quedó el registro."""
    filtros = {"buscar": 1, "mercado": calificacion.mercado, "ejercicio": calificacion.ejercicio}
    return redirect(f"{reverse('calificaciones:consulta')}?{urlencode(filtros)}")


def _factores_ordenados(calificacion):
    por_factor = {v.factor_id: v.valor for v in calificacion.valores.all()}
    return [por_factor.get(n) for n in NUMEROS_FACTOR]


def _procesar(request, form, guardar):
    """Calcular (vuelve a mostrar) o Grabar (llama al servicio). Devuelve form o None."""
    if not form.is_valid():
        return form
    if request.POST.get("accion") == "calcular":
        datos = form.calcular()
        if datos is None:
            return form
        nuevo = CalificacionForm(datos, llave_fija=form.fields["ejercicio"].disabled, initial=form.initial)
        nuevo.is_valid()
        messages.info(request, f"Factores calculados con base {form.base}. Revise y presione «Grabar».")
        return nuevo
    valores = form.valores()
    if valores is None:
        return form
    try:
        form.guardada = guardar(form.datos_basicos(), valores)
    except services.DatosInvalidos as error:
        for clave, motivo in error.errores.items():
            form.add_error(None if clave == "suma" else f"factor_{clave}", motivo)
        return form
    except services.ConflictoVersion:
        form.add_error(None, "Otro usuario modificó esta calificación. Vuelva a abrirla y repita el cambio.")
        return form
    return None


@login_required
@require_http_methods(["GET", "POST"])
def ingresar(request):
    services.exigir(request.user, Permiso.INGRESAR)
    if request.method == "POST":
        form = CalificacionForm(request.POST)
        resultado = _procesar(request, form, lambda datos, valores: services.ingresar(request.user, datos, valores))
        if resultado is None:
            messages.success(request, "Calificación grabada con origen «Corredor – manual».")
            return _volver_a_grilla(form.guardada)
        form = resultado
    else:
        # HU02 esc. 1: precarga mercado y año seleccionados en la consulta.
        form = CalificacionForm(initial={k: request.GET[k] for k in ("mercado", "ejercicio") if request.GET.get(k)})
    return render(request, "calificaciones/formulario.html", {"form": form, "titulo": "Ingresar calificación"})


@login_required
@require_http_methods(["GET", "POST"])
def modificar(request, pk):
    services.exigir(request.user, Permiso.MODIFICAR)
    calificacion = services.obtener_visible(request.user, pk)
    iniciales = iniciales_desde(calificacion)
    if request.method == "POST":
        form = CalificacionForm(request.POST, llave_fija=True, initial=iniciales)
        resultado = _procesar(
            request,
            form,
            lambda datos, valores: services.modificar(
                request.user, pk, form.cleaned_data.get("version"), datos, valores
            ),
        )
        if resultado is None:
            messages.success(request, "Cambios grabados. La versión local queda vigente para su corredor.")
            return _volver_a_grilla(form.guardada)
        form = resultado
    else:
        form = CalificacionForm(initial=iniciales, llave_fija=True)
    return render(
        request,
        "calificaciones/formulario.html",
        {"form": form, "titulo": "Modificar calificación", "calificacion": calificacion},
    )


@login_required
@require_http_methods(["GET", "POST"])
def anular(request, pk):
    services.exigir(request.user, Permiso.ANULAR)
    calificacion = services.obtener_visible(request.user, pk)
    if not calificacion.es_local:
        messages.error(request, "Las calificaciones de Bolsa no se pueden anular desde el mantenedor.")
        return redirect("calificaciones:consulta")
    if request.method == "POST":
        try:
            version = int(request.POST.get("version", ""))
            resultado = services.anular(request.user, pk, version)
        except (ValueError, services.ConflictoVersion):
            messages.error(request, "La calificación cambió mientras confirmaba. Revísela y vuelva a intentar.")
            return redirect("calificaciones:consulta")
        if resultado.vuelve_bolsa:
            messages.success(request, "Calificación anulada. Vuelve a quedar vigente la versión de Bolsa.")
        else:
            messages.success(request, "Calificación anulada.")
        return redirect("calificaciones:consulta")
    return render(
        request,
        "calificaciones/anular.html",
        {"calificacion": calificacion, "vuelve_bolsa": services.existe_bolsa(calificacion)},
    )


@login_required
def historial(request, pk):
    calificacion = services.obtener_visible(request.user, pk)
    return render(
        request,
        "calificaciones/historial.html",
        {"calificacion": calificacion, "registros": services.historial(request.user, calificacion)},
    )
