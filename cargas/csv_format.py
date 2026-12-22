"""Plantilla de desarrollo CSV v1. Sin heurísticas de separador o conversión a float."""
import csv
from datetime import datetime
from hashlib import sha256
import io
import re

from django.core.exceptions import NON_FIELD_ERRORS, ValidationError

from calificaciones.forms import IngresoManualForm
from catalogo.factores import ACTIVOS, PENDIENTES

VERSION_CSV = "csv-desarrollo-1"
CAMPO_FILA = "fila"  # Errores que afectan a la fila completa y no a una columna.
MAX_BYTES = 1024 * 1024
MAX_FILAS = 500
MAX_CELDA = 2048
CAMPOS = ("ejercicio", "mercado", "instrumento", "fecha_pago", "secuencia", "numero_dividendo",
          "tipo_sociedad", "valor_historico", "descripcion", "acogido_isfut", "factor_actualizacion")
ENTEROS = ("ejercicio", "secuencia", "numero_dividendo", "valor_historico")


def encabezados(tipo):
    if tipo not in {"MONTOS", "FACTORES"}:
        raise ValidationError("Selecciona montos o factores.")
    prefijo = "m" if tipo == "MONTOS" else "f"
    return (*CAMPOS, *(f"{prefijo}{n}" for n in range(8, 38)))


def validar_fila(datos, tipo):
    """Reutiliza las validaciones manuales, sumando los campos propios del CSV."""
    errores = []
    if re.fullmatch(r"[0-9]{4}", datos.get("ejercicio", "")) is None:
        errores.append({"campo": "ejercicio", "motivo": "El ejercicio debe tener cuatro dígitos."})
    for campo in ENTEROS:
        value = datos.get(campo, "")
        if campo == "numero_dividendo" and value == "":
            continue
        if re.fullmatch(r"[0-9]+", value) is None:
            errores.append({"campo": campo, "motivo": "Usa un entero sin signo ni separadores."})
    secuencia = datos.get("secuencia", "")
    if secuencia.isascii() and secuencia.isdigit() and len(secuencia) <= 10:
        secuencia = int(secuencia)
    else:
        errores.append({"campo": "secuencia", "motivo": "La secuencia admite hasta 10 dígitos."})
        secuencia = None
    if datos.get("tipo_sociedad") not in {"A", "C"}:
        errores.append({"campo": "tipo_sociedad", "motivo": "Indica A o C."})
    if datos.get("acogido_isfut") not in {"0", "1"}:
        errores.append({"campo": "acogido_isfut", "motivo": "Indica 0 (no) o 1 (sí)."})
    fecha = datos.get("fecha_pago", "")
    if re.fullmatch(r"[0-9]{2}-[0-9]{2}-[0-9]{4}", fecha):
        try:
            fecha = datetime.strptime(fecha, "%d-%m-%Y").date().isoformat()
        except ValueError:
            fecha = ""
    else:
        fecha = ""
    if not fecha:
        errores.append({"campo": "fecha_pago", "motivo": "Usa una fecha válida DD-MM-AAAA."})
    prefijo = "m" if tipo == "MONTOS" else "f"
    for n in PENDIENTES:
        if datos.get(f"{prefijo}{n}", ""):
            errores.append({"campo": f"{prefijo}{n}", "motivo": "F34–F37 siguen bloqueados; deja la celda vacía."})
    normalizados = {name: datos.get(name, "") for name in CAMPOS if name not in {"secuencia", "tipo_sociedad"}}
    normalizados.update(modo=tipo, fecha_pago=fecha, acogido_isfut=datos.get("acogido_isfut") == "1")
    normalizados.update({f"f{n}": datos.get(f"{prefijo}{n}", "") for n in ACTIVOS})
    form = IngresoManualForm(normalizados)
    if not form.is_valid():
        for campo, mensajes in form.errors.items():
            campo_csv = f"{prefijo}{campo[1:]}" if re.fullmatch(r"f[0-9]+", campo) else campo
            if campo == "fecha_pago" and not fecha:
                continue  # Ya se informó arriba: un solo error de fecha por fila.
            if campo == NON_FIELD_ERRORS:
                campo_csv = CAMPO_FILA
            errores.extend({"campo": campo_csv, "motivo": str(mensaje)} for mensaje in mensajes)
    if errores:
        return None, errores
    return {"datos": form.datos_serializables(), "secuencia": secuencia, "tipo_sociedad": datos["tipo_sociedad"],
            "factores": {str(n): format(form.resultado.factores[n], ".8f") for n in ACTIVOS},
            "base": format(form.resultado.base_calculo, "f") if form.resultado.base_calculo is not None else None}, []


def leer_csv(contenido, tipo):
    columnas = encabezados(tipo)
    if not isinstance(contenido, bytes) or not contenido or len(contenido) > MAX_BYTES:
        raise ValidationError("El archivo debe contener datos y no superar 1 MiB.")
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValidationError("Guarda el archivo como CSV UTF-8.") from error
    if "\x00" in texto:
        raise ValidationError("El archivo contiene caracteres no admitidos.")
    reader = csv.reader(io.StringIO(texto, newline=""), delimiter=";", strict=True)
    try:
        if next(reader, None) != list(columnas):
            raise ValidationError("Los encabezados o su orden no coinciden con la plantilla del formato elegido.")
        filas, llaves = [], set()
        for numero, valores in enumerate(reader, 2):
            if len(filas) >= MAX_FILAS:
                raise ValidationError("El archivo supera el máximo de 500 filas de datos.")
            raw = dict(zip(columnas, valores))
            errores = []
            limpio = None
            if len(valores) != len(columnas):
                errores = [{"campo": CAMPO_FILA, "motivo": "La cantidad de columnas no coincide con la plantilla."}]
            elif any(len(valor) > MAX_CELDA for valor in valores):
                errores = [{"campo": CAMPO_FILA, "motivo": "Una celda supera el límite técnico de 2048 caracteres."}]
            else:
                limpio, errores = validar_fila(raw, tipo)
            if limpio:
                datos = limpio["datos"]
                llave = (datos["ejercicio"], datos["mercado"], datos["instrumento"], datos["fecha_pago"], limpio["secuencia"])
                if llave in llaves:
                    errores = [{"campo": "llave", "motivo": "Llave duplicada: se admite solo la primera fila válida del archivo."}]
                    limpio = None
                else:
                    llaves.add(llave)
            filas.append({"fila": numero, "datos_originales": raw, "validacion": "VALIDA" if limpio else "RECHAZADA",
                          "limpio": limpio, "errores": errores})
    except csv.Error as error:
        raise ValidationError("No se pudo leer el CSV: revisa comillas y estructura.") from error
    if not filas:
        raise ValidationError("El archivo no contiene filas de datos.")
    return {"filas": filas, "hash_archivo": sha256(contenido).hexdigest(), "version_csv": VERSION_CSV}


def celda_segura(valor):
    """Neutraliza fórmulas al descargar rechazos para una hoja de cálculo."""
    texto = str(valor)
    if texto.lstrip().startswith(("=", "+", "-", "@")) or texto.startswith(("\t", "\r", "\n")):
        return "'" + texto
    return texto


def plantilla(tipo):
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow(encabezados(tipo))
    return "\ufeff" + output.getvalue()
