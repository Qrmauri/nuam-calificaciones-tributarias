from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from auditoria.models import LogOperacion
from calificaciones import changes
from calificaciones.diferencias import diferencias_modificacion
from calificaciones.forms import IngresoManualForm
from calificaciones.historial import filas_historial
from calificaciones.models import Calificacion
from calificaciones.selectors import LLAVE, llave, obtener_visible, vuelve_bolsa
from catalogo.factores import CATALOGO, PENDIENTES
from catalogo.models import catalogo_vigente, etiquetar_formulario
from cuentas.access import Accion, contexto_de_sesion, corredor_de_sesion
from cuentas.decorators import requiere_corredor
from cuentas.models import Corredor


def iniciales(item, modo=None):
    modo = modo or item.metodo_ingreso
    data = {nombre: getattr(item, nombre) for nombre in (
        "mercado", "ejercicio", "instrumento", "fecha_pago", "valor_historico", "descripcion",
        "numero_dividendo", "factor_actualizacion", "acogido_isfut", "no_inscrito", "tipo_sociedad")}
    data["modo"] = modo
    for factor in item.factores.all():
        data[f"f{factor.numero}"] = factor.valor if modo == "FACTORES" else factor.monto
        if modo == "MONTOS" and factor.editado_manual:
            data[f"ajuste_f{factor.numero}"] = factor.valor
            data["aplicar_ajustes"] = True
    return {name: format(value, "f") if isinstance(value, Decimal) else value for name, value in data.items()}


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@requiere_corredor("calificaciones:listado")
def modificar(request, pk):
    contexto_de_sesion(request).exigir(Accion.MODIFICAR)
    item = obtener_visible(request, pk)
    token_base = request.POST.get("token_base") if request.method == "POST" else changes.preparar_formulario(request, pk, "MODIFICAR")
    modo = request.POST.get("modo") if request.method == "POST" else request.GET.get("modo", item.metodo_ingreso)
    modo = modo if modo in {"FACTORES", "MONTOS"} else item.metodo_ingreso
    form = IngresoManualForm(request.POST if request.method == "POST" else None, initial=iniciales(item, modo), modo=modo,
        registro_existente=True)
    for campo in LLAVE[:-1]:
        form.fields[campo].disabled = True
    if request.method == "POST" and form.is_valid():
        try:
            token = changes.preparar_modificacion(request, token_base, form)
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            factores = [{"numero": n, "concepto": nombre, "valor": form.resultado.factores.get(n),
                "monto": form.cleaned_data.get(f"f{n}") if modo == "MONTOS" else None} for n, nombre in catalogo_vigente()]
            return render(request, "calificaciones/previa_cambio.html", {"item": item, "form": form,
                "token": token, "factores": factores,
                "diferencias": diferencias_modificacion(item, form, [(f["numero"], f["concepto"]) for f in factores])})
    return render(request, "calificaciones/nuevo.html", {"form": etiquetar_formulario(form, catalogo_vigente()), "pendientes": PENDIENTES,
        "titulo": "Modificar calificación", "edicion": True, "token_base": token_base, "item": item})


@login_required
@require_POST
@never_cache
def confirmar_modificacion(request, pk):
    contexto_de_sesion(request).exigir(Accion.MODIFICAR)
    try:
        payload = changes._leer(request, request.POST.get("token"), "MODIFICAR")
        if payload["objetivo"]["id"] != pk:
            raise ValidationError("El formulario corresponde a otro registro.")
        item, changed = changes.confirmar_modificacion(request, request.POST.get("token"))
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("calificaciones:listado")
    except DatabaseError:
        messages.error(request, "No pudimos confirmar el resultado de la modificación y su auditoría en Oracle. Consulta el historial antes de volver a intentarlo.")
        return redirect("calificaciones:modificar", pk=pk)
    messages.success(request, "Modificación y auditoría confirmadas." if changed else "Esta modificación ya estaba confirmada; no se duplicó.")
    return redirect("calificaciones:historial", pk=item.pk)


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@requiere_corredor("calificaciones:listado")
def anular(request, pk):
    contexto_de_sesion(request).exigir(Accion.ANULAR)
    if request.method == "POST":
        try:
            payload = changes._leer(request, request.POST.get("token"), "ANULAR")
            if payload["objetivo"]["id"] != pk:
                raise ValidationError("El formulario corresponde a otro registro.")
            item, changed = changes.confirmar_anulacion(request, request.POST.get("token"))
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
            return redirect("calificaciones:listado")
        except DatabaseError:
            messages.error(request, "No pudimos confirmar el resultado de la anulación y su auditoría en Oracle. Consulta el historial antes de volver a intentarlo.")
            return redirect("calificaciones:listado")
        texto = "Versión local anulada y auditoría confirmada." if changed else "Esta anulación ya estaba confirmada."
        if item.estado == "ANULADA" and vuelve_bolsa(item):
            texto += " La fuente Bolsa vuelve a estar visible para este corredor."
        messages.success(request, texto)
        return redirect("calificaciones:historial", pk=item.pk)
    item = obtener_visible(request, pk)
    token = changes.preparar_formulario(request, pk, "ANULAR")
    return render(request, "calificaciones/anular.html", {"item": item, "token": token,
        "vuelve_bolsa": vuelve_bolsa(item)})


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
@requiere_corredor("calificaciones:listado")
def reactivar(request, pk):
    contexto_de_sesion(request).exigir(Accion.ANULAR)
    item = changes.obtener_propia(request, pk)
    try:
        if request.method == "GET":
            token = changes.preparar_formulario(request, pk, "REACTIVAR")
            return render(request, "calificaciones/reactivar.html", {"item": item, "token": token,
                "prevalece_bolsa": vuelve_bolsa(item)})
        payload = changes._leer(request, request.POST.get("token"), "REACTIVAR")
        if payload["objetivo"]["id"] != pk:
            raise ValidationError("El formulario corresponde a otro registro.")
        item, changed = changes.confirmar_reactivacion(request, request.POST.get("token"))
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    except DatabaseError:
        messages.error(request, "No pudimos confirmar el resultado de la reactivación y su auditoría en Oracle. Consulta el historial antes de volver a intentarlo.")
    else:
        texto = "Calificación reactivada y auditoría confirmada." if changed else "Esta reactivación ya estaba confirmada; no se duplicó."
        if item.estado == "VIGENTE" and vuelve_bolsa(item):
            texto += " Vuelve a prevalecer sobre la fuente Bolsa para este corredor."
        messages.success(request, texto)
    # Una anulada no está en la consulta: su historial es la única página que siempre la muestra.
    return redirect("calificaciones:historial", pk=pk)


@login_required
@require_GET
@never_cache
@requiere_corredor("calificaciones:listado")
def historial(request, pk):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.HISTORICO)
    corredor = corredor_de_sesion(request)
    item = get_object_or_404(Calificacion.objects.filter(Q(corredor_id=corredor) |
        Q(origen="SISTEMA", corredor__isnull=True)), pk=pk)
    logs = LogOperacion.objects.filter(corredor_id=corredor,
        **{"calificacion__"+campo: valor for campo, valor in llave(item).items()}).select_related("usuario")
    conceptos = catalogo_vigente()
    return render(request, "calificaciones/historial.html", {"item": item,
        "corredor": Corredor.objects.get(pk=corredor), "anulada": changes.version_anulada(request, item),
        "puede_reactivar": contexto.permite(Accion.ANULAR), "eventos": [
        {"log": log, "filas": filas_historial(log.antes, log.despues, conceptos)} for log in logs]})
