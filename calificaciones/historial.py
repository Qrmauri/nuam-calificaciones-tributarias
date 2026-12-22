"""Historial con rótulos de pantalla. Solo lee los snapshots; no cambia lo guardado."""
from decimal import Decimal, InvalidOperation

from calificaciones.forms import IngresoManualForm
from calificaciones.models import Calificacion

ROTULOS = {"estado": "Estado", "origen": "Origen", "canal": "Canal de ingreso", "metodo": "Forma de ingreso",
           "secuencia": "Secuencia", "version": "Versión del registro", "version_reglas": "Regla provisional",
           "factores_editados": "Factores ajustados a mano", "carga_id": "Referencia de la carga"}
OPCIONES = {"estado": "estado", "origen": "origen", "canal": "canal_ingreso", "metodo": "metodo_ingreso",
            "mercado": "mercado"}


def _texto(valor, clave=""):
    if valor is None or valor == "":
        return "—"
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if clave in OPCIONES:
        return dict(Calificacion._meta.get_field(OPCIONES[clave]).choices).get(valor, str(valor))
    return str(valor)


def _numero(valor, decimales):
    """Mismo formato a ambos lados: "1" y "1.00000000" se ven, y se comparan, iguales."""
    try:
        return format(Decimal(str(valor)), f".{decimales}f")
    except (InvalidOperation, ValueError):
        return _texto(valor)


def _filas(snapshot, conceptos):
    """Snapshot guardado como {rótulo: texto}, en el orden de la pantalla."""
    if not snapshot:
        return {}
    filas = {rotulo: _texto(snapshot[clave], clave) for clave, rotulo in ROTULOS.items() if clave in snapshot}
    for clave, valor in snapshot.get("campos", {}).items():
        campo = IngresoManualForm.base_fields.get(clave)
        rotulo = campo.label if campo else clave.replace("_", " ").capitalize()
        filas[rotulo] = _numero(valor, 8) if clave == "factor_actualizacion" else _texto(valor, clave)
    if "base_calculo" in snapshot:
        filas["Base de cálculo"] = _numero(snapshot["base_calculo"], 2)
    if "suma_f8_f19" in snapshot:
        filas["Suma F8–F19"] = _numero(snapshot["suma_f8_f19"], 8)
    for grupo, nombre, decimales in (("montos", "Monto", 2), ("factores", "Factor", 8)):
        valores = snapshot.get(grupo) or {}
        for numero, concepto in conceptos:
            if str(numero) in valores:
                filas[f"{nombre} F{numero} · {concepto}"] = _numero(valores[str(numero)], decimales)
    return filas


def filas_historial(antes, despues, conceptos):
    """Un alta muestra todos sus datos; las demás operaciones, solo lo que cambió."""
    previas, nuevas = _filas(antes, conceptos), _filas(despues, conceptos)
    return [{"campo": rotulo, "antes": previas.get(rotulo, "—"), "despues": nuevas.get(rotulo, "—")}
            for rotulo in dict.fromkeys([*nuevas, *previas])
            if (previas.get(rotulo, "—") != nuevas.get(rotulo, "—") if antes else nuevas[rotulo] != "—")]
