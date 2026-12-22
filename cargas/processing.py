"""Confirmación reanudable: Oracle por fila, MongoDB como informe recuperable."""
from datetime import timedelta
import logging
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import DatabaseError, connections, transaction
from django.utils import timezone
from pymongo.errors import PyMongoError

from auditoria.models import LogOperacion
from auditoria.services import AuditoriaService
from calificaciones.forms import MENSAJE_FECHA_FUTURA
from calificaciones.models import Calificacion
from calificaciones.snapshots import snapshot_calificacion
from cargas.access import actor_bloqueado, carga_de_sesion, puede_reactivar
from cargas.csv_format import VERSION_CSV, validar_fila
from cargas.models import Carga
from cargas.oracle import aplicar_merge, llave_csv
from cargas.repositories.mongo import MongoValidationReportRepository
from cargas.validation import MOTIVO_ANULADA, InformeNoDisponible, informe_validado
from catalogo.factores import VERSION_REGLAS
from cuentas.access import corredor_de_sesion

logger = logging.getLogger(__name__)
BLOQUEO_SEGUNDOS = 120


def _log_de_fila(request, carga_id, fila):
    return LogOperacion.objects.using("default").filter(
        carga_id=carga_id, corredor_id=corredor_de_sesion(request), fila_carga=fila,
    ).first()


def _resultado_log(log):
    return {"estado": "CREADA" if log.operacion == "ALTA_CSV" else "ACTUALIZADA",
            "calificacion_id": log.calificacion_id, "log_id": log.pk}


def _asegurar_proceso(carga, token):
    if carga.estado != Carga.Estado.PROCESANDO or carga.token_proceso != token:
        raise ValidationError("La carga está siendo procesada por otra solicitud.")
    carga.bloqueo_hasta = timezone.now() + timedelta(seconds=BLOQUEO_SEGUNDOS)


def _iniciar(request, carga_id):
    with transaction.atomic(using="default", durable=True):
        actor_bloqueado(request)
        carga = carga_de_sesion(request, carga_id, escritura=True, bloquear=True)
        if carga.estado == Carga.Estado.COMPLETADA:
            return carga, None
        if carga.estado == Carga.Estado.PROCESANDO and carga.bloqueo_hasta and carga.bloqueo_hasta > timezone.now():
            raise ValidationError("La carga está en proceso. Consulta su resultado o reanuda después de dos minutos si se interrumpió.")
        if carga.estado not in {Carga.Estado.LISTA, Carga.Estado.PAUSADA, Carga.Estado.PROCESANDO}:
            raise ValidationError("Esta carga no está lista para confirmar.")
        carga.estado, carga.token_proceso = Carga.Estado.PROCESANDO, uuid4()
        carga.bloqueo_hasta = timezone.now() + timedelta(seconds=BLOQUEO_SEGUNDOS)
        carga.save(using="default", update_fields=["estado", "token_proceso", "bloqueo_hasta", "actualizada_en"])
        return carga, carga.token_proceso


def _confirmar_fila(request, carga_id, fila, resultado_previo, token):
    # durable impide envolver todo el archivo en una transacción exterior accidental.
    with transaction.atomic(using="default", durable=True):
        contexto = actor_bloqueado(request)
        carga = carga_de_sesion(request, carga_id, escritura=True, bloquear=True)
        _asegurar_proceso(carga, token)
        log = _log_de_fila(request, carga.pk, fila["fila"])
        if log:
            carga.save(using="default", update_fields=["bloqueo_hasta", "actualizada_en"])
            return _resultado_log(log)
        if resultado_previo and resultado_previo.get("estado") == "RECHAZADA":
            carga.save(using="default", update_fields=["bloqueo_hasta", "actualizada_en"])
            return resultado_previo
        limpio, errores = validar_fila(fila["datos_originales"], carga.tipo)
        if any(error["motivo"] == MENSAJE_FECHA_FUTURA for error in errores):
            raise ValidationError(MENSAJE_FECHA_FUTURA)
        if errores or limpio != fila["limpio"]:
            raise ValidationError("La fila dejó de cumplir las reglas revisadas; vuelve a cargar el archivo.")
        esperado = fila["esperado"]
        try:
            item = Calificacion.objects.using("default").select_for_update().get(**llave_csv(request, limpio))
        except Calificacion.DoesNotExist:
            item = None
        if item and item.estado == Calificacion.Estado.ANULADA:
            # También cubre anulaciones posteriores a la revisión e informes que no las distinguían.
            if not puede_reactivar(contexto):
                raise ValidationError(MOTIVO_ANULADA)
            if esperado["accion"] != "REACTIVAR":
                raise ValidationError("La calificación está anulada y la previsualización no lo indicaba. "
                                      "Vuelve a cargar esta fila para revisar si corresponde reactivarla.")
        if (item.pk if item else None) != esperado["id"] or (item.version if item else 0) != esperado["version"]:
            raise ValidationError("El registro cambió después de la previsualización. Revisa y vuelve a cargar esta fila.")
        if item and item.version >= 999999:
            raise ValidationError("El registro alcanzó el límite de versiones; requiere revisión.")
        antes = snapshot_calificacion(item) if item else {}
        item = aplicar_merge(request, carga, fila["fila"], limpio, version_esperada=esperado["version"])
        log = AuditoriaService.registrar_csv(calificacion=item, usuario_id=contexto.usuario_id,
            carga=carga, fila=fila["fila"], antes=antes, despues=snapshot_calificacion(item))
        if antes:
            carga.total_actualizadas += 1
        else:
            carga.total_creadas += 1
        carga.save(using="default", update_fields=["total_actualizadas", "total_creadas", "bloqueo_hasta", "actualizada_en"])
        return _resultado_log(log)


def _rechazo(motivo):
    return {"estado": "RECHAZADA", "errores": [{"campo": "confirmacion", "motivo": motivo}]}


def _finalizar(request, carga_id, doc, token):
    with transaction.atomic(using="default", durable=True):
        actor_bloqueado(request)
        carga = carga_de_sesion(request, carga_id, escritura=True, bloquear=True)
        _asegurar_proceso(carga, token)
        logs = dict(LogOperacion.objects.using("default").filter(carga=carga, corredor_id=corredor_de_sesion(request))
                    .values_list("fila_carga", "operacion"))
        fallos = sum(1 for fila in doc["validacion"]["filas"] if fila["validacion"] == "VALIDA"
                     and fila["fila"] not in logs and doc["resultados"].get(str(fila["fila"]), {}).get("estado") == "RECHAZADA")
        carga.total_creadas = sum(1 for operacion in logs.values() if operacion == "ALTA_CSV")
        carga.total_actualizadas = sum(1 for operacion in logs.values() if operacion == "ACTUALIZA_CSV")
        carga.total_rechazadas = carga.rechazadas_validacion + fallos
        carga.estado = Carga.Estado.COMPLETADA if carga.pendientes == 0 else Carga.Estado.PAUSADA
        carga.terminada_en = timezone.now() if carga.estado == Carga.Estado.COMPLETADA else None
        carga.token_proceso, carga.bloqueo_hasta = None, None
        carga.save(using="default", update_fields=["total_creadas", "total_actualizadas", "total_rechazadas",
                   "estado", "terminada_en", "token_proceso", "bloqueo_hasta", "actualizada_en"])
        return carga


def _liberar(request, carga_id, token):
    try:
        Carga.objects.using("default").filter(pk=carga_id, corredor_id=corredor_de_sesion(request),
            token_proceso=token, estado=Carga.Estado.PROCESANDO).update(
                estado=Carga.Estado.PAUSADA, token_proceso=None, bloqueo_hasta=None, actualizada_en=timezone.now())
    except DatabaseError:
        logger.error("No se pudo liberar el proceso de carga; el bloqueo temporal vencerá.")


def confirmar_carga(request, carga_id):
    carga = carga_de_sesion(request, carga_id, escritura=True)
    if carga.estado == Carga.Estado.COMPLETADA:
        return carga
    if carga.version_csv != VERSION_CSV or carga.version_reglas != VERSION_REGLAS:
        raise ValidationError("Las reglas cambiaron; vuelve a validar el archivo antes de confirmar.")
    with MongoValidationReportRepository() as repo:
        doc = informe_validado(request, carga, repo)
        carga, token = _iniciar(request, carga.pk)
        if token is None:
            return carga
        try:
            for fila in doc["validacion"]["filas"]:
                if fila["validacion"] != "VALIDA":
                    continue
                try:
                    resultado = _confirmar_fila(request, carga.pk, fila, doc["resultados"].get(str(fila["fila"])), token)
                except ValidationError as error:
                    # Perder el token de proceso detiene la carga, no rechaza una fila.
                    actual = carga_de_sesion(request, carga.pk, escritura=True)
                    if actual.token_proceso != token:
                        raise
                    resultado = _rechazo(error.messages[0])
                except DatabaseError:
                    # Comprobar Oracle antes de afirmar que hubo un rechazo: COMMIT pudo responder tarde.
                    try:
                        if not connections["default"].in_atomic_block:
                            connections["default"].close_if_unusable_or_obsolete()
                        log = _log_de_fila(request, carga.pk, fila["fila"])
                    except DatabaseError as error:
                        raise InformeNoDisponible() from error
                    resultado = _resultado_log(log) if log else _rechazo("No se confirmó esta fila; su cambio y auditoría fueron revertidos.")
                try:
                    repo.registrar_resultado(request, carga.pk, fila["fila"], resultado)
                except (PyMongoError, ValidationError) as error:
                    raise InformeNoDisponible() from error
                doc["resultados"][str(fila["fila"])] = resultado
            return _finalizar(request, carga.pk, doc, token)
        finally:
            _liberar(request, carga.pk, token)
