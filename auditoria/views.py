import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from auditoria.models import LogOperacion
from auditoria.forms import FiltrosAuditoriaForm
from catalogo.factores import CATALOGO
from catalogo.models import catalogo_vigente
from cuentas.access import Accion, contexto_de_sesion, filtrar_por_corredor

ETIQUETAS = {"ejercicio": "Ejercicio", "mercado": "Mercado", "instrumento": "Instrumento",
             "fecha_pago": "Fecha de pago", "valor_historico": "Valor histórico", "descripcion": "Descripción",
             "numero_dividendo": "Número de dividendo", "factor_actualizacion": "Factor de actualización",
             "acogido_isfut": "Acogido a ISFUT", "tipo_sociedad": "Tipo de sociedad"}
CAMPOS_NUMERICOS = {"factor_actualizacion", "valor_historico"}


def mismo_valor(campo, antes, despues):
    """Solo para "Datos modificados": "1" y "1.00000000" son el mismo número.

    "" y None son lo mismo (sin valor): Oracle devuelve "" al leer un texto nulo. 0 y False sí son valores.
    Los demás campos y los valores no convertibles se comparan como antes."""
    if antes in (None, "") and despues in (None, ""):
        return True
    if campo in CAMPOS_NUMERICOS and not isinstance(antes, bool) and not isinstance(despues, bool) \
            and antes is not None and despues is not None:
        try:
            numeros = Decimal(str(antes).strip()), Decimal(str(despues).strip())
        except (InvalidOperation, ValueError):
            pass
        else:
            if all(numero.is_finite() for numero in numeros):
                return numeros[0] == numeros[1]
    return antes == despues


def cambios_calificacion(antes, despues):
    """Filas de "Datos modificados"; no altera los snapshots guardados."""
    anteriores = antes.get("campos", {}) if antes else {}
    return [{"campo": ETIQUETAS.get(campo, campo), "antes": anteriores.get(campo), "despues": valor}
            for campo, valor in despues.get("campos", {}).items()
            if antes and not mismo_valor(campo, anteriores.get(campo), valor)]


def logs_autorizados(request):
    contexto = contexto_de_sesion(request)
    queryset = LogOperacion.objects.select_related("usuario", "corredor", "calificacion", "carga")
    if contexto.permite(Accion.LOG_GLOBAL):
        return queryset
    contexto.exigir(Accion.LOG_LOCAL)
    return filtrar_por_corredor(queryset, request)


@login_required
@require_GET
@never_cache
def listado(request):
    query = logs_autorizados(request)
    form = FiltrosAuditoriaForm(request.GET, global_=contexto_de_sesion(request).permite(Accion.LOG_GLOBAL))
    if form.is_valid():
        datos = form.cleaned_data
        for campo in ("desde", "hasta"):
            if datos.get(campo):
                query = query.filter(**{"fecha__date__"+("gte" if campo == "desde" else "lte"): datos[campo]})
        if datos.get("usuario"):
            query = query.filter(usuario__username__icontains=datos["usuario"])
        if datos.get("instrumento"):
            query = query.filter(calificacion__instrumento__icontains=datos["instrumento"])
        if datos.get("operacion"):
            query = query.filter(operacion=datos["operacion"])
        if datos.get("corredor"):
            query = query.filter(corredor=datos["corredor"])
    else:
        query = query.none()
    parametros = request.GET.copy()
    parametros.pop("page", None)
    pagina = Paginator(query, 30).get_page(request.GET.get("page"))
    return render(request, "auditoria/listado.html", {"pagina": pagina, "form": form, "parametros": parametros.urlencode()})


@login_required
@require_GET
@never_cache
def detalle(request, pk):
    item = get_object_or_404(logs_autorizados(request), pk=pk)
    if item.entidad not in {LogOperacion.Entidad.CALIFICACION, LogOperacion.Entidad.BOLSA}:
        etiquetas = {"id": "ID", "usuario": "Usuario", "rol": "Rol", "corredor_id": "ID del corredor",
                     "corredor_nombre": "Corredor", "activo": "Cuenta activa", "version": "Versión",
                     "nombre": "Nombre", "credencial": "Credencial"}
        claves = list(dict.fromkeys([*item.antes, *item.despues]))
        return render(request, "auditoria/administrativa.html", {"item": item,
            "objetivo": item.despues.get("usuario") or item.despues.get("nombre") or item.despues.get("concepto") or item.usuario.username,
            "cambios": [
            {"campo": etiquetas.get(clave, clave), "antes": item.antes.get(clave), "despues": item.despues.get(clave)}
            for clave in claves if item.antes.get(clave) != item.despues.get(clave)]})
    valores = item.despues.get("factores", {})
    anteriores = item.antes.get("factores", {})
    factores = [{"numero": n, "concepto": concepto,
                 "valor": Decimal(valores[str(n)]) if str(n) in valores else None,
                 "anterior": Decimal(anteriores[str(n)]) if str(n) in anteriores else None}
                for n, concepto in catalogo_vigente()]
    return render(request, "auditoria/detalle.html", {
        "item": item, "corredor_activo": contexto_de_sesion(request).corredor_id,
        "comparar": bool(item.antes) and not item.solo_estado, "antes": json.dumps(item.antes, ensure_ascii=False, indent=2),
        "despues": json.dumps(item.despues, ensure_ascii=False, indent=2),
        "snapshot": item.despues, "factores": factores,
        "cambios": cambios_calificacion(item.antes, item.despues),
    })
