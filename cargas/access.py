from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from cargas.models import Carga
from cuentas.access import Accion, actor_operativo_bloqueado, contexto_de_sesion, corredor_de_sesion


def carga_de_sesion(request, carga_id, *, escritura=False, bloquear=False):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CARGAR if escritura else Accion.CONSULTAR)
    queryset = Carga.objects.using("default").filter(corredor_id=corredor_de_sesion(request))
    if bloquear:
        queryset = queryset.select_for_update()
    carga = get_object_or_404(queryset, pk=carga_id)
    if escritura and carga.usuario_id != contexto.usuario_id and contexto.rol != "ADMIN":
        raise PermissionDenied("Solo quien preparó la carga puede confirmarla o cancelarla.")
    return carga


def puede_reactivar(contexto):
    """Dejar vigente por CSV una calificación anulada queda reservado a ADMIN."""
    return contexto.rol == "ADMIN"


def actor_bloqueado(request):
    """Llamar dentro de atomic, antes de bloquear la cabecera o la calificación."""
    return actor_operativo_bloqueado(request, Accion.CARGAR)
