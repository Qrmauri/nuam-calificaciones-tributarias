"""Catálogo de factores 8 a 37 (hoja 3.1 del HDU)."""

from django.db import models

PRIMER_FACTOR = 8
ULTIMO_FACTOR = 37
NUMEROS_FACTOR = tuple(range(PRIMER_FACTOR, ULTIMO_FACTOR + 1))
# RN02: la suma de los factores 8 a 19 no puede superar 1.
FACTORES_SUMA_MAXIMA = tuple(range(8, 20))
# Según PF-01, los factores 34 a 37 pueden venir vacíos; el resto es obligatorio.
# Supuesto del grupo hasta que nuam confirme el diccionario de datos (D03/D07).
FACTORES_OPCIONALES = frozenset(range(34, 38))


class Factor(models.Model):
    n_factor = models.PositiveSmallIntegerField("N° factor", primary_key=True)
    columna_excel = models.CharField(max_length=10, blank=True)
    concepto = models.CharField(max_length=200)
    tiene_formula = models.BooleanField(default=True)

    class Meta:
        verbose_name = "factor"
        verbose_name_plural = "factores"
        ordering = ["n_factor"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(n_factor__gte=PRIMER_FACTOR, n_factor__lte=ULTIMO_FACTOR),
                name="factor_rango_8_37",
            )
        ]

    def __str__(self):
        return f"F{self.n_factor} {self.concepto}"
