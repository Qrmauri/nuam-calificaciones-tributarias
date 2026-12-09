"""CalculoFactoresService (RN01, RN02). Sin dependencias de interfaz ni base (RNF06).

Toda la aritmética usa Decimal; nunca float.

SUPUESTO PENDIENTE DE VALIDAR: el informe de la Eval 2 no transcribe la fórmula de
RN01. Se implementa factor_n = monto_n / base, con base = suma de los montos 8 a 19
(HU03 esc. 4 habla de "la suma de montos 8 a 19"), redondeado a 8 decimales con
ROUND_HALF_UP (política D03 pendiente). Antes de entregar, contrastar con el ejemplo
del Informe de Diagnóstico (base 368.745.318) y ajustar test_calculo.py.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from catalogo.models import FACTORES_OPCIONALES, FACTORES_SUMA_MAXIMA, NUMEROS_FACTOR

DECIMALES = 8
CUANTO = Decimal(1).scaleb(-DECIMALES)
REDONDEO = ROUND_HALF_UP
SUMA_MAXIMA = Decimal(1)


class ErrorCalculo(ValueError):
    pass


def calcular_base(montos):
    return sum((montos.get(n) or Decimal(0) for n in FACTORES_SUMA_MAXIMA), Decimal(0))


def calcular_factores(montos):
    """montos: {n_factor: Decimal}. Devuelve (base, {n_factor: Decimal | None})."""
    for n, monto in montos.items():
        if monto is not None and monto < 0:
            raise ErrorCalculo(f"El monto {n} no puede ser negativo.")
    base = calcular_base(montos)
    if base == 0:
        raise ErrorCalculo("Base de cálculo en cero.")
    factores = {}
    for n in NUMEROS_FACTOR:
        monto = montos.get(n)
        factores[n] = None if monto is None else (monto / base).quantize(CUANTO, rounding=REDONDEO)
    return base, factores


def validar_factor(valor):
    """Devuelve el motivo del error o None. HU04 esc. 3."""
    if not isinstance(valor, Decimal):
        try:
            valor = Decimal(str(valor))
        except (InvalidOperation, ValueError):
            return "Debe ser numérico."
    if not valor.is_finite():
        return "Debe ser numérico."
    if valor < 0:
        return "No puede ser negativo."
    if valor > 1:
        return "No puede ser mayor que 1."
    if valor.as_tuple().exponent < -DECIMALES:
        return f"Admite como máximo {DECIMALES} decimales."
    return None


def validar_factores(factores):
    """factores: {n_factor: Decimal | None}. Devuelve {campo: motivo}; vacío si es válido.

    La clave "suma" informa RN02 con la suma obtenida y el límite (HU04 esc. 4).
    """
    errores = {}
    for n in NUMEROS_FACTOR:
        valor = factores.get(n)
        if valor is None:
            if n not in FACTORES_OPCIONALES:
                errores[n] = "Es obligatorio."
            continue
        motivo = validar_factor(valor)
        if motivo:
            errores[n] = motivo
    if not errores:
        suma = sum((factores.get(n) or Decimal(0) for n in FACTORES_SUMA_MAXIMA), Decimal(0))
        if suma > SUMA_MAXIMA:
            errores["suma"] = (
                f"La suma de los factores 8 a 19 es {suma}; el máximo permitido es {SUMA_MAXIMA}."
            )
    return errores
