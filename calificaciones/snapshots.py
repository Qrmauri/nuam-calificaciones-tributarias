from decimal import Decimal


def snapshot_calificacion(item):
    """Valores confirmables; decimales como texto, sin referencias a la vista actual."""
    campos = {name: getattr(item, name) for name in (
        "ejercicio", "mercado", "instrumento", "fecha_pago", "valor_historico", "descripcion",
        "numero_dividendo", "factor_actualizacion", "acogido_isfut", "tipo_sociedad", "no_inscrito",
    )}
    valores = list(item.factores.all())
    return {
        "id": item.pk, "corredor_id": item.corredor_id, "secuencia": item.secuencia,
        "origen": item.origen, "estado": item.estado, "metodo": item.metodo_ingreso,
        "factores_editados": item.factores_editados,
        "canal": item.canal_ingreso, "version": item.version, "version_reglas": item.version_reglas,
        "carga_id": str(item.ultima_carga_id) if item.ultima_carga_id else None,
        "campos": {name: format(value, "f") if isinstance(value, Decimal)
                   else value if value is None or isinstance(value, (bool, int)) else str(value)
                   for name, value in campos.items()},
        "base_calculo": format(item.base_calculo, "f") if item.base_calculo is not None else None,
        "suma_f8_f19": format(item.suma_f8_f19, ".8f"),
        "factores": {str(f.numero): format(f.valor, ".8f") for f in valores},
        "montos": {str(f.numero): format(f.monto, "f") for f in valores if f.monto is not None},
    }
