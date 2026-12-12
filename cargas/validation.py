from hashlib import sha256
from hmac import compare_digest
import json
from pathlib import PurePosixPath, PureWindowsPath

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from pymongo.errors import PyMongoError

from calificaciones.models import Calificacion
from cargas.access import actor_bloqueado, carga_de_sesion, puede_reactivar
from cargas.csv_format import CAMPO_FILA, VERSION_CSV, leer_csv
from cargas.models import Carga
from cargas.oracle import llave_csv
from cargas.repositories.mongo import MongoValidationReportRepository
from catalogo.factores import VERSION_REGLAS
from cuentas.access import Accion, contexto_de_sesion

MOTIVO_ANULADA = ("No se cargó porque esta calificación fue anulada. "
                  "Si debe volver a estar vigente, pide a Revisión que la reactive.")


class InformeNoDisponible(ValidationError):
    def __init__(self):
        super().__init__("El informe no está disponible. Las filas ya confirmadas se conservan; consulta los totales y vuelve a intentarlo más tarde.")


def hash_informe(validacion):
    contenido = json.dumps(validacion, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(contenido.encode("utf-8")).hexdigest()


def preparar_carga(request, *, contenido, nombre_archivo, tipo):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CARGAR)
    parsed = leer_csv(contenido, tipo)
    nombre = PureWindowsPath(PurePosixPath(nombre_archivo).name).name
    if not nombre.lower().endswith(".csv") or len(nombre) > 200:
        raise ValidationError("El archivo debe tener extensión .csv y un nombre de hasta 200 caracteres.")
    for fila in parsed["filas"]:
        fila["esperado"] = None
        if fila["validacion"] == "VALIDA":
            item = Calificacion.objects.using("default").filter(**llave_csv(request, fila["limpio"])).first()
            anulada = item is not None and item.estado == Calificacion.Estado.ANULADA
            if anulada and not puede_reactivar(contexto):
                fila.update(validacion="RECHAZADA", limpio=None,
                            errores=[{"campo": CAMPO_FILA, "motivo": MOTIVO_ANULADA}])
                continue
            fila["esperado"] = {"id": item.pk if item else None, "version": item.version if item else 0,
                                "accion": "REACTIVAR" if anulada else "ACTUALIZAR" if item else "CREAR"}
    validacion = {**parsed, "corredor_id": contexto.corredor_id, "usuario_id": contexto.usuario_id,
                  "tipo": tipo, "version_reglas": VERSION_REGLAS}
    validas = sum(1 for fila in parsed["filas"] if fila["validacion"] == "VALIDA")
    total = len(parsed["filas"])
    with transaction.atomic(using="default", durable=True):
        actor_bloqueado(request)
        carga = Carga.objects.using("default").create(
            corredor_id=contexto.corredor_id, usuario_id=contexto.usuario_id, tipo=tipo,
            nombre_archivo=nombre, hash_archivo=parsed["hash_archivo"], hash_informe=hash_informe(validacion),
            version_csv=VERSION_CSV, version_reglas=VERSION_REGLAS, total_leidas=total,
            total_validas=validas, rechazadas_validacion=total-validas, total_rechazadas=total-validas,
        )
    try:
        with MongoValidationReportRepository() as repo:
            repo.guardar(request, carga.pk, validacion)
    except (PyMongoError, ValidationError):
        carga.estado = Carga.Estado.ERROR_INFORME
    else:
        carga.estado = Carga.Estado.LISTA if validas else Carga.Estado.SIN_VALIDAS
    carga.save(using="default", update_fields=["estado", "actualizada_en"])
    return carga


def informe_validado(request, carga, repo):
    try:
        doc = repo.obtener(request, carga.pk)
    except PyMongoError as error:
        raise InformeNoDisponible() from error
    if not doc:
        raise InformeNoDisponible()
    try:
        comprobado = compare_digest(hash_informe(doc["validacion"]), carga.hash_informe)
    except (KeyError, ValueError, TypeError):
        comprobado = False
    if not comprobado:
        raise ValidationError("El informe fue alterado o está incompleto. Vuelve a cargar el archivo.")
    return doc


def cancelar_carga(request, carga_id):
    with transaction.atomic(using="default", durable=True):
        actor_bloqueado(request)
        carga = carga_de_sesion(request, carga_id, escritura=True, bloquear=True)
        if carga.estado not in {Carga.Estado.LISTA, Carga.Estado.SIN_VALIDAS, Carga.Estado.ERROR_INFORME}:
            raise ValidationError("Solo puedes cancelar antes de iniciar la confirmación.")
        carga.estado, carga.terminada_en = Carga.Estado.CANCELADA, timezone.now()
        carga.save(using="default", update_fields=["estado", "terminada_en", "actualizada_en"])
    return carga
