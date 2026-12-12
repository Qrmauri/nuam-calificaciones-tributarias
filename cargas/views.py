import csv
from decimal import Decimal
import io

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from pymongo.errors import PyMongoError

from auditoria.models import LogOperacion
from cargas.access import carga_de_sesion
from cargas.csv_format import CAMPO_FILA, MAX_BYTES, celda_segura, plantilla
from cargas.forms import SubirCsvForm
from cargas.models import Carga
from cargas.processing import confirmar_carga
from cargas.repositories.mongo import MongoValidationReportRepository
from cargas.validation import InformeNoDisponible, cancelar_carga, informe_validado, preparar_carga
from catalogo.factores import CATALOGO
from catalogo.models import catalogo_vigente
from cuentas.access import Accion, contexto_de_sesion, filtrar_por_corredor
from cuentas.decorators import requiere_corredor

ESTADOS_FILA = {"VALIDA": "Válida", "RECHAZADA": "Rechazada", "CREADA": "Creada",
                "ACTUALIZADA": "Actualizada", "CANCELADA": "Cancelada"}
ACCIONES_FILA = {"CREAR": "Crear", "ACTUALIZAR": "Actualizar", "REACTIVAR": "Reactivar (anulada)"}
# Los informes ya guardados conservan los nombres internos; se traducen al mostrarlos.
CAMPOS_VISIBLES = {NON_FIELD_ERRORS: CAMPO_FILA, "confirmacion": "confirmación"}


def _informe(request, carga):
    try:
        with MongoValidationReportRepository() as repo:
            return informe_validado(request, carga, repo)
    except PyMongoError as error:
        raise InformeNoDisponible() from error


def _filas(request, carga, doc):
    # Oracle prevalece si el informe todavía no refleja una fila ya confirmada.
    logs = {log.fila_carga: log for log in filtrar_por_corredor(
        LogOperacion.objects.filter(carga=carga).select_related("calificacion"), request)}
    filas = []
    for source in doc["validacion"]["filas"]:
        fila = {**source, "resultado": doc["resultados"].get(str(source["fila"]), {})}
        fila["estado"] = source["validacion"]
        fila["errores_visibles"] = source["errores"] + fila["resultado"].get("errores", [])
        if source["fila"] in logs:
            log = logs[source["fila"]]
            fila["estado"] = "CREADA" if log.operacion == "ALTA_CSV" else "ACTUALIZADA"
            fila["calificacion_id"] = log.calificacion_id
            fila["calificacion_anulada"] = log.calificacion.estado == "ANULADA"
            fila["errores_visibles"] = []
        elif fila["resultado"].get("estado") == "RECHAZADA":
            fila["estado"] = "RECHAZADA"
        elif source["validacion"] == "VALIDA" and carga.estado == "CANCELADA":
            fila["estado"] = "CANCELADA"
        fila["errores_visibles"] = [{**error, "campo": CAMPOS_VISIBLES.get(error["campo"], error["campo"])}
                                    for error in fila["errores_visibles"]]
        accion = (source["esperado"] or {}).get("accion")
        fila["estado_texto"] = ESTADOS_FILA[fila["estado"]]
        fila["accion_texto"] = ACCIONES_FILA.get(accion, "")
        fila["por_reactivar"] = accion == "REACTIVAR" and fila["estado"] == "VALIDA"
        filas.append(fila)
    return filas


@login_required
@require_GET
@never_cache
@requiere_corredor("cargas:listado")
def listado(request):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CONSULTAR)
    queryset = filtrar_por_corredor(Carga.objects.select_related("usuario"), request)
    return render(request, "cargas/listado.html", {"pagina": Paginator(queryset, 20).get_page(request.GET.get("page")),
                                                  "puede_cargar": contexto.permite(Accion.CARGAR)})


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@requiere_corredor("cargas:nueva")
def nueva(request):
    contexto_de_sesion(request).exigir(Accion.CARGAR)
    form = SubirCsvForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        archivo = form.cleaned_data["archivo"]
        try:
            carga = preparar_carga(request, contenido=archivo.read(MAX_BYTES+1), nombre_archivo=archivo.name,
                                   tipo=form.cleaned_data["tipo"])
        except ValidationError as error:
            form.add_error(None, error)
        except DatabaseError:
            return render(request, "cargas/error_oracle.html", status=503)
        else:
            if carga.estado == "ERROR_INFORME":
                messages.error(request, "No se pudo preparar el informe. No se incorporaron calificaciones; vuelve a validar el archivo.")
            return redirect("cargas:detalle", carga_id=carga.pk)
    return render(request, "cargas/nueva.html", {"form": form})


@login_required
@require_GET
@never_cache
def descargar_plantilla(request, tipo):
    contexto_de_sesion(request).exigir(Accion.CARGAR)
    try:
        contenido = plantilla(tipo)
    except ValidationError as error:
        raise Http404 from error
    response = HttpResponse(contenido, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="nuam-{tipo.lower()}.csv"'
    return response


@login_required
@require_GET
@never_cache
@requiere_corredor("cargas:listado")
def detalle(request, carga_id):
    carga = carga_de_sesion(request, carga_id)
    contexto = contexto_de_sesion(request)
    error, filas = None, []
    try:
        filas = _filas(request, carga, _informe(request, carga))
    except ValidationError as issue:
        error = issue.messages[0]
    propietario = contexto.permite(Accion.CARGAR) and (carga.usuario_id == contexto.usuario_id or contexto.rol == "ADMIN")
    procesando = carga.estado == "PROCESANDO" and carga.bloqueo_hasta and carga.bloqueo_hasta > timezone.now()
    return render(request, "cargas/detalle.html", {
        "carga": carga, "pagina": Paginator(filas, 25).get_page(request.GET.get("page")), "error_informe": error,
        "por_reactivar": [fila["fila"] for fila in filas if fila["por_reactivar"]],
        "puede_confirmar": propietario and not error and not procesando and carga.estado in {"LISTA", "PAUSADA", "PROCESANDO"},
        "puede_cancelar": propietario and carga.estado in {"LISTA", "SIN_VALIDAS", "ERROR_INFORME"},
        "repetido": filtrar_por_corredor(Carga.objects.filter(hash_archivo=carga.hash_archivo).exclude(pk=carga.pk), request).exists(),
    })


@login_required
@require_GET
@never_cache
@requiere_corredor("cargas:listado")
def fila_detalle(request, carga_id, numero):
    carga = carga_de_sesion(request, carga_id)
    try:
        filas = _filas(request, carga, _informe(request, carga))
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("cargas:detalle", carga_id=carga.pk)
    fila = next((item for item in filas if item["fila"] == numero), None)
    if fila is None:
        raise Http404
    valores = fila["limpio"]["factores"] if fila["limpio"] else {}
    factores = [{"numero": n, "concepto": concepto, "valor": Decimal(valores[str(n)]) if str(n) in valores else None}
                for n, concepto in catalogo_vigente()]
    return render(request, "cargas/fila.html", {"carga": carga, "fila": fila, "factores": factores})


@login_required
@require_POST
@never_cache
def confirmar(request, carga_id):
    try:
        carga = confirmar_carga(request, carga_id)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    except DatabaseError:
        return render(request, "cargas/error_oracle.html", {"carga_id": carga_id}, status=503)
    else:
        messages.success(request, "Carga completada. Revisa los totales y el detalle de cada fila." if carga.estado == "COMPLETADA"
                         else "La carga está pendiente de cierre. Revisa los resultados antes de reanudar.")
    return redirect("cargas:detalle", carga_id=carga_id)


@login_required
@require_POST
@never_cache
def cancelar(request, carga_id):
    try:
        cancelar_carga(request, carga_id)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    else:
        messages.success(request, "Carga cancelada antes de confirmar. No se incorporaron calificaciones.")
    return redirect("cargas:detalle", carga_id=carga_id)


@login_required
@require_GET
@never_cache
@requiere_corredor("cargas:listado")
def rechazos(request, carga_id):
    carga = carga_de_sesion(request, carga_id)
    try:
        filas = _filas(request, carga, _informe(request, carga))
    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("cargas:detalle", carga_id=carga.pk)
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow(["fila", "estado", "campo", "motivo", "valor"])
    for fila in filas:
        for error in fila["errores_visibles"]:
            writer.writerow([fila["fila"], fila["estado_texto"], celda_segura(error["campo"]), celda_segura(error["motivo"]),
                             celda_segura(fila["datos_originales"].get(error["campo"], ""))])
    response = HttpResponse("\ufeff" + output.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="rechazos.csv"'
    return response
