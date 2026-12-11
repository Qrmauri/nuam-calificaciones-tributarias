import json
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from auditoria.models import LogOperacion
from catalogo.factores import CATALOGO
from cuentas.access import Accion, contexto_de_sesion, filtrar_por_corredor

ETIQUETAS = {"ejercicio": "Ejercicio", "mercado": "Mercado", "instrumento": "Instrumento",
             "fecha_pago": "Fecha de pago", "valor_historico": "Valor histórico", "descripcion": "Descripción",
             "numero_dividendo": "Número de dividendo", "factor_actualizacion": "Factor de actualización",
             "acogido_isfut": "Acogido a ISFUT", "tipo_sociedad": "Tipo de sociedad"}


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
    pagina = Paginator(logs_autorizados(request), 30).get_page(request.GET.get("page"))
    return render(request, "auditoria/listado.html", {"pagina": pagina})


@login_required
@require_GET
@never_cache
def detalle(request, pk):
    item = get_object_or_404(logs_autorizados(request), pk=pk)
    if item.entidad != LogOperacion.Entidad.CALIFICACION:
        etiquetas = {"id": "ID", "usuario": "Usuario", "rol": "Rol", "corredor_id": "ID del corredor",
                     "corredor_nombre": "Corredor", "activo": "Cuenta activa", "version": "Versión",
                     "nombre": "Nombre", "credencial": "Credencial"}
        claves = list(dict.fromkeys([*item.antes, *item.despues]))
        return render(request, "auditoria/administrativa.html", {"item": item,
            "objetivo": item.despues.get("usuario") or item.despues.get("nombre") or item.usuario.username,
            "cambios": [
            {"campo": etiquetas.get(clave, clave), "antes": item.antes.get(clave), "despues": item.despues.get(clave)}
            for clave in claves if item.antes.get(clave) != item.despues.get(clave)]})
    valores = item.despues.get("factores", {})
    anteriores = item.antes.get("factores", {})
    factores = [{"numero": n, "concepto": concepto,
                 "valor": Decimal(valores[str(n)]) if str(n) in valores else None,
                 "anterior": Decimal(anteriores[str(n)]) if str(n) in anteriores else None}
                for n, concepto in CATALOGO]
    return render(request, "auditoria/detalle.html", {
        "item": item, "antes": json.dumps(item.antes, ensure_ascii=False, indent=2),
        "despues": json.dumps(item.despues, ensure_ascii=False, indent=2),
        "snapshot": item.despues, "factores": factores,
        "cambios": [{"campo": ETIQUETAS.get(campo, campo), "antes": item.antes.get("campos", {}).get(campo), "despues": valor}
                    for campo, valor in item.despues.get("campos", {}).items()
                    if item.antes and item.antes.get("campos", {}).get(campo) != valor],
    })
