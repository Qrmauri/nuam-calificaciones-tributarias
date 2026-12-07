"""Homologación de desarrollo leída del catálogo del grupo; requiere aprobación nuam."""

VERSION_REGLAS = "desarrollo-1"
ACTIVOS = tuple(range(8, 34))
PENDIENTES = tuple(range(34, 38))
MERCADOS = (("ACC", "Acciones"), ("CFI", "Cuotas de fondos de inversión"), ("FMU", "Fondos mutuos"))
CONCEPTOS = (
    "Renta afecta con crédito IDPC generado desde el 01.01.2017",
    "Renta afecta con crédito IDPC acumulado hasta el 31.12.2016",
    "Renta con derecho a crédito por pago de IDPC voluntario",
    "Renta afecta sin derecho a crédito",
    "Rentas RAP y diferencia inicial de sociedad acogida al ex art. 14 ter A",
    "Otras rentas percibidas sin prioridad en el orden de imputación",
    "Exceso de distribuciones desproporcionadas, N.º 9 del art. 14 A",
    "Utilidades afectadas con ISFUT, Ley 20.780",
    "Rentas hasta el 31.12.1983 y/o utilidades con ISFUT, Ley 21.210",
    "Rentas exentas de IGC, art. 11 Ley 18.401, afectas a IA",
    "Rentas exentas de IGC y/o IA",
    "Ingresos no constitutivos de renta",
    "Desde 2017, renta afecta, sin restitución hasta 2019, sin devolución",
    "Desde 2017, renta afecta, sin restitución hasta 2019, con devolución",
    "Desde 2017, renta afecta, sin restitución desde 2020, sin devolución",
    "Desde 2017, renta afecta, sin restitución desde 2020, con devolución",
    "Desde 2017, renta afecta, con restitución, sin devolución",
    "Desde 2017, renta afecta, con restitución, con devolución",
    "Desde 2017, renta exenta, con restitución, sin devolución",
    "Desde 2017, renta exenta, con restitución, con devolución",
    "Crédito por impuestos soportados en el extranjero IPE, desde 2017",
    "Hasta 2016, renta afecta, sin devolución",
    "Hasta 2016, renta afecta, con devolución",
    "Hasta 2016, renta exenta, sin devolución",
    "Hasta 2016, renta exenta, con devolución",
    "Crédito IPE acumulado hasta 2016",
    "Crédito por impuesto de tasa adicional, ex art. 21 LIR",
    "Tasa efectiva del crédito FUT TEF",
    "Tasa efectiva del crédito FUNT TEX",
    "Devolución de capital, art. 17 N.º 7 LIR",
)
CATALOGO = tuple((numero, concepto) for numero, concepto in enumerate(CONCEPTOS, 8))
