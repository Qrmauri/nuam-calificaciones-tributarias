from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from cargas.models import Carga
from cuentas.access import Accion, contexto_de_sesion, corredor_de_sesion
from cuentas.models import Usuario


def carga_de_sesion(request, carga_id, *, escritura=False, bloquear=False):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CARGAR if escritura else Accion.CONSULTAR)
    queryset = Carga.objects.using("default").filter(corredor_id=corredor_de_sesion(request))
    if bloquear:
        queryset = queryset.select_for_update()
    carga = get_object_or_404(queryset, pk=carga_id)
    if escritura and carga.usuario_id != contexto.usuario_id:
        raise PermissionDenied("Solo quien preparó la carga puede confirmarla o cancelarla.")
    return carga


def actor_bloqueado(request):
    """Llamar dentro de atomic, antes de bloquear la cabecera o la calificación."""
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CARGAR)
    try:
        actor = Usuario.objects.using("default").select_for_update().get(pk=contexto.usuario_id)
    except Usuario.DoesNotExist as error:
        raise PermissionDenied("La cuenta ya no está disponible.") from error
    if not actor.is_active or actor.rol != "OPERADOR" or actor.corredor_id != contexto.corredor_id:
        raise PermissionDenied("La cuenta cambió. Inicia sesión nuevamente.")
    return contexto
