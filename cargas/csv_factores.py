"""Lectura y validación del CSV de factores (HU07, hoja «3.1 Archivo de carga»).

Formato propuesto (pendiente D04): UTF-8, separador «;», fecha DD-MM-AAAA,
decimales con coma o punto y sin separador de miles. No escribe en la base.
"""

import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from calculo.servicio import validar_factor, validar_factores
from calificaciones.models import Mercado, TipoSociedad
from catalogo.models import NUMEROS_FACTOR

SEPARADOR = ";"
MAX_BYTES = 2 * 1024 * 1024
MAX_FILAS = 5000
COLUMNAS_BASICAS = (
    "Ejercicio", "Mercado", "Instrumento", "Fecha", "Secuencia",
    "Numero_dividendo", "Tipo_sociedad", "Valor_historico", "Descripcion",
)
COLUMNAS_FACTOR = tuple(f"Factor_{n:02d}" for n in NUMEROS_FACTOR)
COLUMNAS = COLUMNAS_BASICAS + COLUMNAS_FACTOR
ESQUEMA = (
    ("Ejercicio", "Numérico, 4 dígitos", "Sí"),
    ("Mercado", "Texto: " + ", ".join(Mercado.values), "Sí"),
    ("Instrumento", "Texto, hasta 50", "Sí"),
    ("Fecha", "Fecha de pago DD-MM-AAAA", "Sí"),
    ("Secuencia", "Numérico, hasta 10 dígitos", "Sí"),
    ("Numero_dividendo", "Numérico, hasta 10 dígitos (vacío = 0)", "No"),
    ("Tipo_sociedad", "A o C", "Sí"),
    ("Valor_historico", "Numérico, hasta 10 dígitos", "Sí"),
    ("Descripcion", "Texto, hasta 200", "Sí"),
    ("Factor_08 … Factor_33", "Entre 0 y 1, hasta 8 decimales; F8–F19 suman ≤ 1", "Sí"),
    ("Factor_34 … Factor_37", "Entre 0 y 1, hasta 8 decimales", "No"),
)


class ArchivoInvalido(Exception):
    """Error que impide procesar el archivo completo (sin opción de confirmar)."""


def plantilla():
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=SEPARADOR, lineterminator="\r\n")
    escritor.writerow(COLUMNAS)
    ejemplo = ["2026", "ACC", "SIM-A", "12-11-2026", "1", "0", "A", "100", "Dividendo de ejemplo"]
    factores = ["0" for _ in NUMEROS_FACTOR]
    factores[0], factores[11] = "0,6", "0,4"
    factores[-4:] = ["", "", "", ""]
    escritor.writerow(ejemplo + factores)
    return "﻿" + salida.getvalue()


def _entero(texto, digitos, obligatorio=True):
    texto = texto.strip()
    if not texto:
        if obligatorio:
            raise ValueError("Es obligatorio.")
        return 0
    if not texto.isdigit():
        raise ValueError("Debe ser un número entero sin puntos ni signos.")
    if len(texto.lstrip("0") or "0") > digitos:
        raise ValueError(f"Admite como máximo {digitos} dígitos.")
    return int(texto)


def _texto(texto, largo):
    texto = texto.strip()
    if not texto:
        raise ValueError("Es obligatorio.")
    if len(texto) > largo:
        raise ValueError(f"Admite como máximo {largo} caracteres.")
    return texto


def _fecha(texto):
    texto = texto.strip()
    try:
        # strptime rechaza fechas inexistentes como 31-02-2025.
        return datetime.strptime(texto, "%d-%m-%Y").date()
    except ValueError:
        raise ValueError("Debe ser una fecha real con formato DD-MM-AAAA.") from None


def _factor(texto):
    texto = texto.strip().replace(",", ".")
    if not texto:
        return None
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        raise ValueError("Debe ser numérico.") from None
    motivo = validar_factor(valor)
    if motivo:
        raise ValueError(motivo)
    return valor


def _validar_fila(registro):
    datos, errores = {}, []

    def campo(nombre, funcion, *args):
        try:
            return funcion(registro.get(nombre) or "", *args)
        except ValueError as error:
            errores.append({"campo": nombre, "motivo": str(error)})
            return None

    ejercicio = campo("Ejercicio", _entero, 4)
    if ejercicio is not None and ejercicio < 1900:
        errores.append({"campo": "Ejercicio", "motivo": "Debe tener 4 dígitos."})
    mercado = (registro.get("Mercado") or "").strip().upper()
    if mercado not in Mercado.values:
        errores.append({"campo": "Mercado", "motivo": f"Valores permitidos: {', '.join(Mercado.values)}."})
    tipo = (registro.get("Tipo_sociedad") or "").strip().upper()
    if tipo not in TipoSociedad.values:
        errores.append({"campo": "Tipo_sociedad", "motivo": "Debe ser A o C."})
    datos.update(
        ejercicio=ejercicio,
        mercado=mercado,
        instrumento=campo("Instrumento", _texto, 50),
        fecha_pago=campo("Fecha", _fecha),
        secuencia=campo("Secuencia", _entero, 10),
        numero_dividendo=campo("Numero_dividendo", _entero, 10, False),
        tipo_sociedad=tipo,
        valor_historico=campo("Valor_historico", _entero, 10),
        descripcion=campo("Descripcion", _texto, 200),
    )
    if datos["secuencia"] == 0:
        errores.append({"campo": "Secuencia", "motivo": "Debe ser mayor que 0."})
    factores = {}
    for n, columna in zip(NUMEROS_FACTOR, COLUMNAS_FACTOR):
        try:
            factores[n] = _factor(registro.get(columna) or "")
        except ValueError as error:
            errores.append({"campo": columna, "motivo": str(error)})
            factores[n] = Decimal(0)  # evita duplicar el error como "obligatorio"
    if not any(e["campo"].startswith("Factor_") for e in errores):
        for clave, motivo in validar_factores(factores).items():
            columna = "Factores 8 a 19" if clave == "suma" else f"Factor_{clave:02d}"
            errores.append({"campo": columna, "motivo": motivo})
    return datos, factores, errores


def serializar(datos, factores):
    """Fila válida en forma JSON (para MongoDB): fechas ISO y decimales como texto."""
    return {
        **{k: v for k, v in datos.items() if k != "fecha_pago"},
        "fecha_pago": datos["fecha_pago"].isoformat(),
        "factores": {str(n): None if v is None else format(v, "f") for n, v in factores.items()},
    }


def deserializar(fila):
    datos = {k: v for k, v in fila.items() if k not in ("fecha_pago", "factores")}
    datos["fecha_pago"] = datetime.strptime(fila["fecha_pago"], "%Y-%m-%d").date()
    factores = {int(n): None if v is None else Decimal(v) for n, v in fila["factores"].items()}
    return datos, factores


def leer(contenido):
    """Devuelve la lista de filas validadas. Lanza ArchivoInvalido si no se puede procesar."""
    if len(contenido) > MAX_BYTES:
        raise ArchivoInvalido(f"El archivo supera {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ArchivoInvalido("Codificación no válida: guarde el archivo como CSV UTF-8.") from None
    lector = csv.DictReader(io.StringIO(texto, newline=""), delimiter=SEPARADOR)
    encabezados = [c.strip() for c in (lector.fieldnames or [])]
    faltantes = [c for c in COLUMNAS if c not in encabezados]
    sobrantes = [c for c in encabezados if c not in COLUMNAS]
    if faltantes or sobrantes:
        detalle = []
        if faltantes:
            detalle.append("faltan " + ", ".join(faltantes))
        if sobrantes:
            detalle.append("sobran " + ", ".join(sobrantes))
        raise ArchivoInvalido(f"Encabezados inválidos ({'; '.join(detalle)}). Separador esperado: «{SEPARADOR}».")
    lector.fieldnames = encabezados
    filas, vistas = [], {}
    for numero, registro in enumerate(lector, start=2):
        if numero - 1 > MAX_FILAS:
            raise ArchivoInvalido(f"El archivo supera {MAX_FILAS} filas.")
        if None in registro:
            filas.append({"fila": numero, "estado": "RECHAZADA", "errores": [{"campo": "—", "motivo": "La fila tiene más columnas que el encabezado."}]})
            continue
        if not any((v or "").strip() for v in registro.values()):
            continue
        datos, factores, errores = _validar_fila(registro)
        if not errores:
            llave = (datos["ejercicio"], datos["mercado"], datos["instrumento"], datos["fecha_pago"], datos["secuencia"])
            if llave in vistas:
                errores.append({"campo": "Llave", "motivo": f"Llave duplicada en el archivo; se admitió la fila {vistas[llave]}."})
            else:
                vistas[llave] = numero
        fila = {"fila": numero, "estado": "RECHAZADA" if errores else "VALIDA", "errores": errores}
        fila["resumen"] = {
            "instrumento": (registro.get("Instrumento") or "").strip()[:50],
            "fecha": (registro.get("Fecha") or "").strip()[:10],
            "secuencia": (registro.get("Secuencia") or "").strip()[:10],
        }
        if not errores:
            fila["datos"] = serializar(datos, factores)
        filas.append(fila)
    if not filas:
        raise ArchivoInvalido("El archivo no tiene filas de datos.")
    return filas
