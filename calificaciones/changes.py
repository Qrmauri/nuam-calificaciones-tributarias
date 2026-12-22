"""Cambios manuales firmados: versión revisada, corredor de sesión y log atómico."""
from uuid import UUID, uuid4

from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.forms import IngresoManualForm
from calificaciones.models import Calificacion, FactorCalificacion
from calificaciones.selectors import LLAVE, llave, obtener_visible
from calificaciones.snapshots import snapshot_calificacion
from catalogo.factores import ACTIVOS, VERSION_REGLAS
from cuentas.access import Accion, actor_operativo_bloqueado, contexto_de_sesion, corredor_de_sesion

SALT = "calificaciones.cambios.v1"
# Reactivar deshace una anulación: lo autoriza el mismo permiso.
PERMISOS = {"MODIFICAR": Accion.MODIFICAR, "ANULAR": Accion.ANULAR, "REACTIVAR": Accion.ANULAR}
EDITABLES = ("descripcion", "valor_historico", "numero_dividendo", "factor_actualizacion",
             "acogido_isfut", "no_inscrito", "tipo_sociedad")


def _contexto(request, accion):
    contexto = contexto_de_sesion(request)
    contexto.exigir(PERMISOS[accion])
    corredor_de_sesion(request)
    return contexto


def _local(request, item, bloquear=False):
    if item.corredor_id is not None:
        return item
    query = Calificacion.objects.using("default")
    if bloquear:
        query = query.select_for_update()
    try:
        return query.get(corredor_id=corredor_de_sesion(request), **llave(item))
    except Calificacion.DoesNotExist:
        return None


def obtener_propia(request, pk):
    """Registro del corredor de sesión en cualquier estado; las anuladas no son visibles en la consulta."""
    return get_object_or_404(Calificacion, pk=pk, corredor_id=corredor_de_sesion(request))


def version_anulada(request, item):
    """Versión local anulada de la misma llave, también si se mira la fuente Bolsa que volvió a prevalecer."""
    local = _local(request, item)
    return local if local is not None and local.estado == "ANULADA" else None


def _identidad(request, item, local=None):
    return {"id": item.pk, "version": item.version,
            "local_id": local.pk if local else None, "local_version": local.version if local else 0}


def preparar_formulario(request, pk, accion):
    contexto = _contexto(request, accion)
    item = obtener_propia(request, pk) if accion == "REACTIVAR" else obtener_visible(request, pk)
    if accion == "ANULAR" and item.corredor_id is None:
        raise PermissionDenied("La fuente Bolsa no se puede anular. Solo se anulan versiones locales.")
    if accion == "REACTIVAR" and item.estado != "ANULADA":
        raise ValidationError("La calificación ya está vigente; no hay nada que reactivar.")
    return signing.dumps({"usuario": contexto.usuario_id, "corredor": contexto.corredor_id,
        "acceso": request.user.version_acceso, "accion": accion, "reglas": VERSION_REGLAS,
        "objetivo": _identidad(request, item, _local(request, item)), "solicitud": str(uuid4())}, salt=SALT)


def _leer(request, token, accion):
    contexto = _contexto(request, accion)
    try:
        if not isinstance(token, str) or len(token) > 20000:
            raise ValueError
        payload = signing.loads(token, salt=SALT, max_age=1800)
        if (payload["usuario"] != contexto.usuario_id or payload["corredor"] != contexto.corredor_id
                or payload["acceso"] != request.user.version_acceso or payload["accion"] != accion):
            raise PermissionDenied("El formulario pertenece a otro usuario, contexto o versión de acceso.")
        if payload["reglas"] != VERSION_REGLAS:
            raise ValueError
        UUID(payload["solicitud"])
        return payload
    except (signing.BadSignature, ValueError, KeyError, TypeError) as error:
        raise ValidationError("El formulario venció o fue alterado. Vuelve a revisar el registro.") from error


def preparar_modificacion(request, token, form):
    payload = _leer(request, token, "MODIFICAR")
    item = obtener_visible(request, payload["objetivo"]["id"])
    if _identidad(request, item, _local(request, item)) != payload["objetivo"]:
        raise ValidationError("El registro cambió después de abrir el formulario. Vuelve a revisarlo.")
    if not form.is_valid():
        raise ValidationError("Corrige los datos antes de previsualizar.")
    for nombre in LLAVE[:-1]:
        if form.cleaned_data[nombre] != getattr(item, nombre):
            raise ValidationError("La llave del registro no se modifica.")
    payload["datos"] = form.datos_serializables()
    return signing.dumps(payload, salt=SALT)


def _bloquear_objetivo(request, payload, estado="VIGENTE"):
    esperado = payload["objetivo"]
    try:
        item = Calificacion.objects.using("default").select_for_update().get(pk=esperado["id"])
    except Calificacion.DoesNotExist as error:
        raise Http404("Calificación no encontrada.") from error
    if item.corredor_id is not None and item.corredor_id != corredor_de_sesion(request):
        raise Http404("Calificación no encontrada.")
    local = _local(request, item, bloquear=True)
    if item.estado != estado or _identidad(request, item, local) != esperado:
        raise ValidationError("El registro cambió después de la revisión. Vuelve a abrirlo.")
    return item, local


def _recibo(request, solicitud):
    return LogOperacion.objects.using("default").filter(solicitud_id=solicitud,
        usuario_id=request.user.pk, corredor_id=corredor_de_sesion(request)).first()


def confirmar_modificacion(request, token):
    payload = _leer(request, token, "MODIFICAR")
    if "datos" not in payload:
        raise ValidationError("Primero debes previsualizar la modificación.")
    form = IngresoManualForm(payload["datos"], registro_existente=True)
    if not form.is_valid():
        raise ValidationError("La modificación dejó de cumplir las reglas.")
    solicitud = UUID(payload["solicitud"])
    with transaction.atomic(using="default", durable=True):
        contexto = actor_operativo_bloqueado(request, Accion.MODIFICAR)
        recibo = _recibo(request, solicitud)
        if recibo:
            return recibo.calificacion, False
        visible, item = _bloquear_objetivo(request, payload)
        for campo in LLAVE[:-1]:
            if form.cleaned_data[campo] != getattr(visible, campo):
                raise ValidationError("La llave del registro no se modifica.")
        antes = snapshot_calificacion(item or visible)
        if item is None:
            item = Calificacion(**llave(visible), corredor_id=contexto.corredor_id, solicitud_id=solicitud)
        else:
            if item.version >= 999999:
                raise ValidationError("El registro alcanzó el límite de versiones.")
            item.version += 1
        for campo in EDITABLES:
            valor = form.cleaned_data.get(campo)
            setattr(item, campo, (valor or None) if campo == "tipo_sociedad" else valor)
        item.estado, item.origen, item.canal_ingreso = "VIGENTE", "CORREDOR", "AJUSTE"
        item.metodo_ingreso = form.cleaned_data["modo"]
        item.base_calculo, item.suma_f8_f19 = form.resultado.base_calculo, form.resultado.suma_f8_f19
        item.version_reglas, item.modificada_en = VERSION_REGLAS, timezone.now()
        item.factores_editados = bool(getattr(form, "ajustados", ()))
        item.save(using="default")
        FactorCalificacion.objects.using("default").filter(calificacion=item).delete()
        FactorCalificacion.objects.using("default").bulk_create([
            FactorCalificacion(calificacion=item, numero=n, valor=form.resultado.factores[n],
                monto=form.cleaned_data[f"f{n}"] if item.metodo_ingreso == "MONTOS" else None,
                editado_manual=n in getattr(form, "ajustados", ())) for n in ACTIVOS])
        AuditoriaService.registrar_cambio(calificacion=item, usuario_id=contexto.usuario_id,
            operacion="MODIFICA_MANUAL", solicitud_id=solicitud, antes=antes, despues=snapshot_calificacion(item))
        return item, True


def confirmar_anulacion(request, token):
    payload = _leer(request, token, "ANULAR")
    solicitud = UUID(payload["solicitud"])
    with transaction.atomic(using="default", durable=True):
        contexto = actor_operativo_bloqueado(request, Accion.ANULAR)
        recibo = _recibo(request, solicitud)
        if recibo:
            return recibo.calificacion, False
        visible, item = _bloquear_objetivo(request, payload)
        if visible.corredor_id is None or item is None:
            raise PermissionDenied("La fuente Bolsa no se anula.")
        if item.version >= 999999:
            raise ValidationError("El registro alcanzó el límite de versiones.")
        antes = snapshot_calificacion(item)
        item.estado, item.version, item.modificada_en = "ANULADA", item.version+1, timezone.now()
        item.save(using="default", update_fields=["estado", "version", "modificada_en"])
        AuditoriaService.registrar_cambio(calificacion=item, usuario_id=contexto.usuario_id,
            operacion="ANULA_MANUAL", solicitud_id=solicitud, antes=antes, despues=snapshot_calificacion(item))
        return item, True


def confirmar_reactivacion(request, token):
    payload = _leer(request, token, "REACTIVAR")
    solicitud = UUID(payload["solicitud"])
    with transaction.atomic(using="default", durable=True):
        contexto = actor_operativo_bloqueado(request, Accion.ANULAR)
        recibo = _recibo(request, solicitud)
        if recibo:
            return recibo.calificacion, False
        _, item = _bloquear_objetivo(request, payload, estado="ANULADA")
        if item.version >= 999999:
            raise ValidationError("El registro alcanzó el límite de versiones.")
        antes = snapshot_calificacion(item)
        item.estado, item.version, item.modificada_en = "VIGENTE", item.version+1, timezone.now()
        item.save(using="default", update_fields=["estado", "version", "modificada_en"])
        AuditoriaService.registrar_cambio(calificacion=item, usuario_id=contexto.usuario_id,
            operacion="REACTIVA_MANUAL", solicitud_id=solicitud, antes=antes, despues=snapshot_calificacion(item))
        return item, True
