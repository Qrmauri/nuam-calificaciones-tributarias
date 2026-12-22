import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from calificaciones.forms import FiltrosForm, IngresoManualForm
from calificaciones.models import Calificacion
from calificaciones.selectors import vigentes
from calificaciones.services import confirmar_ingreso, leer_previa, preparar_ingreso
from catalogo.factores import CATALOGO, PENDIENTES
from catalogo.models import catalogo_vigente, etiquetar_formulario
from cuentas.access import Accion, contexto_de_sesion, filtrar_por_corredor
from cuentas.decorators import requiere_corredor

logger = logging.getLogger(__name__)


def filas_factores(calificacion, catalogo=CATALOGO):
    valores = {factor.numero: factor for factor in calificacion.factores.all()}
    return [{"numero": numero, "concepto": concepto, "factor": valores.get(numero)} for numero, concepto in catalogo]


@login_required
@require_GET
@never_cache
@requiere_corredor("calificaciones:listado")
def listado(request):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CONSULTAR)
    catalogo = catalogo_vigente()
    form = FiltrosForm(request.GET)
    queryset = vigentes(request)
    if form.is_valid():
        for campo in ("mercado", "ejercicio"):
            if form.cleaned_data[campo]:
                queryset = queryset.filter(**{campo: form.cleaned_data[campo]})
        if form.cleaned_data["instrumento"]:
            queryset = queryset.filter(instrumento__icontains=form.cleaned_data["instrumento"])
        origen = form.cleaned_data["origen"]
        if origen == "SISTEMA":
            queryset = queryset.filter(origen="SISTEMA")
        elif origen == "MANUAL":
            queryset = queryset.filter(canal_ingreso__in=["MANUAL", "AJUSTE"])
        elif origen == "ARCHIVO":
            queryset = queryset.filter(canal_ingreso="ARCHIVO")
    else:
        queryset = queryset.none()
    if "limpiar" in request.GET:
        queryset, form = queryset.none(), FiltrosForm()
    completa = request.GET.get("vista") == "completa"
    if completa:
        queryset = queryset.prefetch_related("factores")
    pagina = Paginator(queryset, 20).get_page(request.GET.get("page"))
    parametros = request.GET.copy()
    parametros.pop("page", None)
    otra_vista = parametros.copy()
    otra_vista.pop("vista", None)
    if not completa:
        otra_vista["vista"] = "completa"
    if pagina.number > 1:
        otra_vista["page"] = pagina.number
    return render(request, "calificaciones/listado.html", {
        "completa": completa, "otra_vista": otra_vista.urlencode(),
        "form": form, "pagina": pagina, "parametros": parametros.urlencode(), "catalogo": catalogo,
        "filas": [(item, filas_factores(item, catalogo) if completa else []) for item in pagina],
        "puede_ingresar": contexto.permite(Accion.INGRESAR),
    })


@login_required
@require_GET
@never_cache
@requiere_corredor("calificaciones:listado")
def detalle(request, pk):
    contexto_de_sesion(request).exigir(Accion.CONSULTAR)
    item = get_object_or_404(vigentes(request).prefetch_related("factores"), pk=pk)
    contexto = contexto_de_sesion(request)
    return render(request, "calificaciones/detalle.html", {"item": item, "factores": filas_factores(item, catalogo_vigente()),
        "puede_modificar": contexto.permite(Accion.MODIFICAR), "puede_anular": contexto.permite(Accion.ANULAR) and item.corredor_id is not None})


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@requiere_corredor("calificaciones:nuevo")
def nuevo(request):
    contexto_de_sesion(request).exigir(Accion.INGRESAR)
    catalogo = catalogo_vigente()
    modo = "FACTORES" if request.GET.get("modo") == "FACTORES" else "MONTOS"
    if request.method == "POST" and request.POST.get("accion") == "editar":
        try:
            _, _, form = leer_previa(request, request.POST.get("token"))
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect("calificaciones:nuevo")
    else:
        form = IngresoManualForm(request.POST if request.method == "POST" else None, modo=modo)
        if request.method == "POST" and form.is_valid():
            token = preparar_ingreso(request, form)
            valores = [{"numero": numero, "concepto": concepto, "valor": form.resultado.factores.get(numero),
                        "monto": form.cleaned_data.get(f"f{numero}") if form.modo_ingreso == "MONTOS" else None}
                       for numero, concepto in catalogo]
            return render(request, "calificaciones/previa.html", {"form": form, "token": token, "factores": valores})
    return render(request, "calificaciones/nuevo.html", {"form": etiquetar_formulario(form, catalogo), "pendientes": PENDIENTES})


@login_required
@require_POST
@never_cache
def confirmar(request):
    try:
        item, creada = confirmar_ingreso(request, request.POST.get("token"))
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("calificaciones:nuevo")
    except DatabaseError:
        # No registrar datos tributarios, contraseñas ni parámetros SQL en el log técnico.
        logger.error("No se pudo confirmar el alta manual en Oracle; transacción revertida.")
        return render(request, "calificaciones/error_guardado.html", {"token": request.POST.get("token", "")}, status=503)
    messages.success(request, "Calificación y auditoría guardadas." if creada else "Esta confirmación ya estaba guardada; no se duplicó.")
    return redirect("calificaciones:detalle", pk=item.pk)
