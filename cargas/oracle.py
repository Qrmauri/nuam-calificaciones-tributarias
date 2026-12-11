"""MERGE parametrizado por llave natural; solo dentro de la transacción de una fila."""
from uuid import uuid5

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connections

from calificaciones.forms import IngresoManualForm
from calificaciones.models import Calificacion, FactorCalificacion
from catalogo.factores import ACTIVOS, VERSION_REGLAS
from cuentas.access import Accion, contexto_de_sesion, corredor_de_sesion


def llave_csv(request, limpio):
    datos = limpio["datos"]
    return {"corredor_id": corredor_de_sesion(request), "ejercicio": int(datos["ejercicio"]),
            "mercado": datos["mercado"], "instrumento": datos["instrumento"],
            "fecha_pago": datos["fecha_pago"], "secuencia": limpio["secuencia"]}


def aplicar_merge(request, carga, fila, limpio, *, version_esperada):
    contexto = contexto_de_sesion(request)
    contexto.exigir(Accion.CARGAR)
    if carga.corredor_id != corredor_de_sesion(request):
        raise PermissionDenied("Carga fuera del corredor de sesión.")
    if not connections["default"].in_atomic_block:
        raise RuntimeError("El MERGE y su auditoría requieren una transacción de fila.")
    form = IngresoManualForm(limpio["datos"])
    if not form.is_valid():
        raise ValidationError("La fila dejó de cumplir las reglas de validación.")
    datos, resultado = form.cleaned_data, form.resultado
    columnas = (
        "CORREDOR_ID", "EJERCICIO", "MERCADO", "INSTRUMENTO", "FECHA_PAGO", "SECUENCIA",
        "NUMERO_DIVIDENDO", "VALOR_HISTORICO", "DESCRIPCION", "ACOGIDO_ISFUT", "FACTOR_ACTUALIZACION",
        "METODO_INGRESO", "CANAL_INGRESO", "BASE_CALCULO", "SUMA_F8_F19", "VERSION_REGLAS",
        "TIPO_SOCIEDAD", "ULTIMA_CARGA_ID", "SOLICITUD_ID", "VERSION_ESPERADA",
    )
    parametros = [contexto.corredor_id, datos["ejercicio"], datos["mercado"], datos["instrumento"],
                  datos["fecha_pago"], limpio["secuencia"], datos["numero_dividendo"], datos["valor_historico"],
                  datos["descripcion"], int(datos["acogido_isfut"]), datos["factor_actualizacion"],
                  carga.tipo, "ARCHIVO", resultado.base_calculo, resultado.suma_f8_f19, VERSION_REGLAS,
                  limpio["tipo_sociedad"], carga.pk.hex, uuid5(carga.pk, str(fila)).hex, version_esperada]
    # Todos los identificadores SQL proceden de la tupla constante, nunca del CSV.
    source = ", ".join(f"%s AS {columna}" for columna in columnas)
    on = " AND ".join(f"t.{columna}=s.{columna}" for columna in columnas[:6])
    updates = ", ".join(f"t.{columna}=s.{columna}" for columna in columnas[6:18])
    inserts = ", ".join((*columnas[:19], "VERSION", "CREADA_EN", "ORIGEN", "ESTADO", "NO_INSCRITO", "FACTORES_EDITADOS"))
    values = ", ".join([f"s.{columna}" for columna in columnas[:19]] +
        ["1", "SYS_EXTRACT_UTC(SYSTIMESTAMP)", "'CORREDOR'", "'VIGENTE'", "0", "0"])
    sql = f"""MERGE INTO CALIFICACION t USING (SELECT {source} FROM DUAL) s ON ({on})
              WHEN MATCHED THEN UPDATE SET {updates}, t.VERSION=t.VERSION+1,
                  t.ESTADO='VIGENTE', t.FACTORES_EDITADOS=0, t.MODIFICADA_EN=SYS_EXTRACT_UTC(SYSTIMESTAMP)
                  WHERE t.VERSION=s.VERSION_ESPERADA
              WHEN NOT MATCHED THEN INSERT ({inserts}) VALUES ({values})
                  WHERE s.VERSION_ESPERADA=0"""
    with connections["default"].cursor() as cursor:
        cursor.execute(sql, parametros)
        if cursor.rowcount != 1:
            raise ValidationError("El registro cambió después de la previsualización.", code="conflicto_version")
    item = Calificacion.objects.using("default").get(**llave_csv(request, limpio))
    FactorCalificacion.objects.using("default").filter(calificacion=item).delete()
    FactorCalificacion.objects.using("default").bulk_create([
        FactorCalificacion(calificacion=item, numero=n, valor=resultado.factores[n],
                           monto=datos[f"f{n}"] if carga.tipo == "MONTOS" else None)
        for n in ACTIVOS
    ])
    return item
