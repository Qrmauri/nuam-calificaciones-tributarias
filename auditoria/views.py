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


def logs_autorizados(request):
    contexto = contexto_de_sesion(request)
    queryset = LogOperacion.objects.select_related("usuario", "corredor", "calificacion")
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
    valores = item.despues.get("factores", {})
    factores = [{"numero": n, "concepto": concepto,
                 "valor": Decimal(valores[str(n)]) if str(n) in valores else None}
                for n, concepto in CATALOGO]
    return render(request, "auditoria/detalle.html", {
        "item": item, "antes": json.dumps(item.antes, ensure_ascii=False, indent=2),
        "despues": json.dumps(item.despues, ensure_ascii=False, indent=2),
        "snapshot": item.despues, "factores": factores,
    })
