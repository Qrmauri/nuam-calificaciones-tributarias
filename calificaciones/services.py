"""Único camino de alta manual. Contexto de sesión + una transacción Oracle."""
from uuid import UUID, uuid4

from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connections, transaction

from auditoria.services import AuditoriaService
from calificaciones.forms import MENSAJE_FECHA_FUTURA, IngresoManualForm
from calificaciones.models import Calificacion, FactorCalificacion
from calificaciones.snapshots import snapshot_calificacion
from catalogo.factores import ACTIVOS, VERSION_REGLAS
from cuentas.access import Accion, actor_operativo_bloqueado, contexto_de_sesion

SALT = "calificaciones.alta-manual.v1"
VIGENCIA_PREVIA = 1800


def preparar_ingreso(request, form):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.INGRESAR)
    if not form.is_valid():
        raise ValidationError("Corrige los datos antes de previsualizar.")
    return signing.dumps({
        "usuario": contexto.usuario_id, "corredor": contexto.corredor_id,
        "solicitud": str(uuid4()), "reglas": VERSION_REGLAS, "datos": form.datos_serializables(),
    }, salt=SALT)


def leer_previa(request, token):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.INGRESAR)
    try:
        if not isinstance(token, str) or len(token) > 16384:
            raise ValueError
        payload = signing.loads(token, salt=SALT, max_age=VIGENCIA_PREVIA)
        if payload["usuario"] != contexto.usuario_id or payload["corredor"] != contexto.corredor_id:
            raise PermissionDenied("La previsualización pertenece a otra sesión de usuario.")
        if payload["reglas"] != VERSION_REGLAS:
            raise ValueError
        solicitud_id = UUID(payload["solicitud"])
        form = IngresoManualForm(payload["datos"])
        if not form.is_valid():
            if form.has_error("fecha_pago", "fecha_futura"):
                raise ValidationError(MENSAJE_FECHA_FUTURA)
            raise ValueError
        return contexto, solicitud_id, form
    except (signing.BadSignature, ValueError, KeyError, TypeError) as error:
        raise ValidationError("La previsualización venció o fue alterada. Vuelve a revisar los datos.") from error


def confirmar_ingreso(request, token):
    contexto, solicitud_id, form = leer_previa(request, token)
    # Recalcula desde los datos firmados; no acepta factores ni corredor del POST.
    data = form.cleaned_data
    resultado = form.resultado
    with transaction.atomic(using="default"):
        # Serializa las altas del mismo usuario y comprueba cambios de rol/corredor.
        actor_operativo_bloqueado(request, Accion.INGRESAR)
        existente = Calificacion.objects.using("default").filter(solicitud_id=solicitud_id, corredor_id=contexto.corredor_id).first()
        if existente:
            return existente, False
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT CALIFICACION_MANUAL_SEQ.NEXTVAL FROM DUAL")
            secuencia = int(cursor.fetchone()[0])
        campos = {name: data[name] for name in (
            "ejercicio", "mercado", "instrumento", "fecha_pago", "valor_historico",
            "descripcion", "numero_dividendo", "factor_actualizacion", "acogido_isfut", "no_inscrito",
        )}
        calificacion = Calificacion.objects.using("default").create(
            **campos, tipo_sociedad=data.get("tipo_sociedad") or None, corredor_id=contexto.corredor_id, solicitud_id=solicitud_id,
            secuencia=secuencia, metodo_ingreso=data["modo"], base_calculo=resultado.base_calculo,
            suma_f8_f19=resultado.suma_f8_f19, version_reglas=VERSION_REGLAS,
            factores_editados=bool(form.ajustados),
        )
        FactorCalificacion.objects.using("default").bulk_create([
            FactorCalificacion(calificacion=calificacion, numero=numero, valor=resultado.factores[numero],
                               monto=data[f"f{numero}"] if data["modo"] == "MONTOS" else None,
                               editado_manual=numero in form.ajustados)
            for numero in ACTIVOS
        ])
        AuditoriaService.registrar_alta(calificacion=calificacion, usuario_id=contexto.usuario_id,
                                       snapshot=snapshot_calificacion(calificacion))
        return calificacion, True
