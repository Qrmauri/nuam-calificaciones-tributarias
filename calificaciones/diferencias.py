"""Tabla Antes/Después de "Revisar modificación". Solo lee; no guarda ni firma nada."""
from decimal import Decimal

from catalogo.factores import ACTIVOS

EDITABLES = ("valor_historico", "descripcion", "numero_dividendo", "factor_actualizacion",
             "acogido_isfut", "no_inscrito", "tipo_sociedad")
NUMERICOS = {"valor_historico", "numero_dividendo", "factor_actualizacion"}


def _texto(field, valor):
    """Palabras de la pantalla: Sí/No y la opción elegida, no el código guardado."""
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    opciones = getattr(field, "choices", None)
    if opciones is not None:
        return dict(opciones).get("" if valor is None else valor, valor)
    return "" if valor is None else str(valor)


def _numero(valor):
    return None if valor is None else Decimal(valor)


def diferencias_modificacion(item, form, conceptos):
    """Compara el registro actual con el formulario ya validado y devuelve solo lo que cambia.

    Cada fila: campo (rótulo), antes, despues y factor (True si se muestra con 8 decimales)."""
    datos, filas = form.cleaned_data, []

    def agregar(campo, antes, despues, factor=False):
        if antes != despues:
            filas.append({"campo": campo, "antes": antes, "despues": despues, "factor": factor})

    modo = form.fields["modo"]
    agregar(modo.label, _texto(modo, item.metodo_ingreso), _texto(modo, datos["modo"]))
    for nombre in EDITABLES:
        field = form.fields[nombre]
        antes, despues = getattr(item, nombre), datos.get(nombre)
        if nombre in NUMERICOS:
            agregar(field.label, _numero(antes), _numero(despues), factor=nombre == "factor_actualizacion")
        else:
            agregar(field.label, _texto(field, antes), _texto(field, despues))
    base_nueva = form.resultado.base_calculo
    agregar("Base de cálculo", _numero(item.base_calculo) if item.base_calculo is not None else "No aplica",
            _numero(base_nueva) if base_nueva is not None else "No aplica")
    actuales = {factor.numero: factor for factor in item.factores.all()}
    por_montos = item.metodo_ingreso == "MONTOS" and datos["modo"] == "MONTOS"
    for numero, concepto in conceptos:
        if numero not in ACTIVOS:
            continue
        actual = actuales.get(numero)
        if por_montos:
            agregar(f"Monto F{numero} · {concepto}", _numero(actual.monto if actual else None),
                    _numero(datos.get(f"f{numero}")))
        agregar(f"Factor F{numero} · {concepto}", _numero(actual.valor if actual else None),
                _numero(form.resultado.factores.get(numero)), factor=True)
    return filas
