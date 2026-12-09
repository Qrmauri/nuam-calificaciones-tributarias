"""CargaMasivaService (HU07, HU09, RN08).

Previsualizar: valida el CSV, guarda el informe por fila en MongoDB y la cabecera
CARGA en Oracle, sin tocar las calificaciones. Confirmar: procesa cada fila válida
en su propia transacción Oracle con su log. No hay transacción compartida entre
Oracle y MongoDB: si MongoDB falla al previsualizar, la cabecera se revierte.
"""

import csv
import hashlib
import io
import logging

from django.db import transaction
from django.http import Http404

from cargas import csv_factores
from cargas.models import Carga
from cargas.repositories.mongo import InformeCargaRepository
from calificaciones import services as calificaciones
from cuentas.models import Permiso

logger = logging.getLogger(__name__)


class InformeNoDisponible(Exception):
    """MongoDB no respondió o el informe ya no existe."""


def repositorio():
    # Punto único para reemplazarlo en pruebas.
    return InformeCargaRepository()


def previsualizar(usuario, archivo):
    calificaciones.exigir(usuario, Permiso.CARGAR)
    contenido = archivo.read(csv_factores.MAX_BYTES + 1)
    filas = csv_factores.leer(contenido)  # ArchivoInvalido corta aquí, sin escribir nada
    for fila in filas:
        if fila["estado"] == "VALIDA":
            datos, _ = csv_factores.deserializar(fila["datos"])
            fila["accion"] = "ACTUALIZAR" if calificaciones.existe_local(usuario.corredor_id, datos) else "CREAR"
    hash_archivo = hashlib.sha256(contenido).hexdigest()
    repetida = Carga.objects.filter(
        corredor_id=usuario.corredor_id, hash_archivo=hash_archivo, estado=Carga.Estado.CONFIRMADA
    ).exists()
    try:
        with transaction.atomic():
            carga = Carga.objects.create(
                corredor_id=usuario.corredor_id,
                usuario=usuario,
                nombre_archivo=(getattr(archivo, "name", "") or "archivo.csv")[:255],
                hash_archivo=hash_archivo,
                leidas=len(filas),
                rechazadas=sum(f["estado"] == "RECHAZADA" for f in filas),
                a_crear=sum(f.get("accion") == "CREAR" for f in filas),
                a_actualizar=sum(f.get("accion") == "ACTUALIZAR" for f in filas),
            )
            repositorio().guardar(carga.pk, usuario.corredor_id, {"filas": filas, "tipo": carga.tipo})
    except calificaciones.DatosInvalidos:
        raise
    except Exception as error:
        logger.exception("No se pudo guardar el informe de validación en MongoDB")
        raise InformeNoDisponible("El servicio de validación no está disponible. Intente más tarde.") from error
    return carga, repetida


def obtener(usuario, pk):
    calificaciones.exigir(usuario, Permiso.CARGAR)
    carga = Carga.objects.filter(pk=pk, corredor_id=usuario.corredor_id).first()
    if carga is None:
        raise Http404("Carga no encontrada.")
    return carga


def informe(usuario, carga):
    try:
        documento = repositorio().obtener(carga.pk, usuario.corredor_id)
    except Exception as error:
        logger.exception("No se pudo leer el informe de validación")
        raise InformeNoDisponible("El servicio de validación no está disponible.") from error
    if documento is None:
        raise InformeNoDisponible("El informe de esta carga ya no está disponible.")
    return documento


def confirmar(usuario, pk):
    calificaciones.exigir(usuario, Permiso.CARGAR)
    # Evita doble confirmación: solo una petición pasa de PREVIA a PROCESANDO.
    tomadas = Carga.objects.filter(pk=pk, corredor_id=usuario.corredor_id, estado=Carga.Estado.PREVIA).update(
        estado=Carga.Estado.PROCESANDO
    )
    carga = obtener(usuario, pk)
    if not tomadas:
        return carga
    try:
        documento = informe(usuario, carga)
    except InformeNoDisponible:
        Carga.objects.filter(pk=pk).update(estado=Carga.Estado.PREVIA)
        raise
    resultados = []
    for fila in documento["filas"]:
        if fila["estado"] != "VALIDA":
            continue
        datos, factores = csv_factores.deserializar(fila["datos"])
        try:
            resultado = calificaciones.aplicar_fila_carga(usuario, carga, datos, factores)
        except Exception:
            # La transacción de la fila se revirtió completa (cambio y log).
            logger.exception("Falló la grabación de la fila %s de la carga %s", fila["fila"], carga.pk)
            resultado = "FALLIDA"
        resultados.append({"fila": fila["fila"], "resultado": resultado})
    carga.creadas = sum(r["resultado"] == "CREADA" for r in resultados)
    carga.actualizadas = sum(r["resultado"] == "ACTUALIZADA" for r in resultados)
    carga.fallidas = sum(r["resultado"] == "FALLIDA" for r in resultados)
    carga.estado = Carga.Estado.CONFIRMADA
    carga.save(update_fields=["creadas", "actualizadas", "fallidas", "estado"])
    try:
        repositorio().actualizar_resultados(carga.pk, usuario.corredor_id, resultados)
    except Exception:
        logger.exception("No se pudieron guardar los resultados en MongoDB; Oracle ya tiene los totales")
    return carga


def cancelar(usuario, pk):
    calificaciones.exigir(usuario, Permiso.CARGAR)
    if Carga.objects.filter(pk=pk, corredor_id=usuario.corredor_id, estado=Carga.Estado.PREVIA).update(
        estado=Carga.Estado.CANCELADA
    ):
        try:
            repositorio().eliminar(pk, usuario.corredor_id)
        except Exception:
            logger.exception("No se pudo eliminar el informe de la carga cancelada %s", pk)


def reporte_rechazos(documento):
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=csv_factores.SEPARADOR, lineterminator="\r\n")
    escritor.writerow(["Fila", "Campo", "Motivo"])
    for fila in documento["filas"]:
        for error in fila.get("errores", []):
            escritor.writerow([fila["fila"], error["campo"], error["motivo"]])
    return "﻿" + salida.getvalue()
