from django.contrib import admin

from catalogo.models import Factor


@admin.register(Factor)
class FactorAdmin(admin.ModelAdmin):
    list_display = ("n_factor", "columna_excel", "concepto", "tiene_formula")
