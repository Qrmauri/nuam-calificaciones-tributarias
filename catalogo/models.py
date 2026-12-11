from django.db import models


class Factor(models.Model):
    numero = models.PositiveSmallIntegerField(primary_key=True)
    concepto = models.CharField(max_length=200)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "FACTOR_CATALOGO"
        ordering = ["numero"]
        constraints = [models.CheckConstraint(condition=models.Q(numero__gte=8, numero__lte=37), name="catalogo_numero_ck")]


def catalogo_vigente():
    from catalogo.factores import CATALOGO
    nombres = dict(Factor.objects.values_list("numero", "concepto"))
    return tuple((n, nombres.get(n, concepto)) for n, concepto in CATALOGO)


def etiquetar_formulario(form, catalogo):
    for n, concepto in catalogo:
        if f"f{n}" in form.fields:
            form.fields[f"f{n}"].label = f"F{n} · {concepto}"
    return form
