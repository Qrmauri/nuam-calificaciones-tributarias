from django.contrib import admin

from cargas.models import Carga


@admin.register(Carga)
class CargaAdmin(admin.ModelAdmin):
    list_display = ("pk", "corredor", "usuario", "nombre_archivo", "estado", "leidas", "creadas", "actualizadas", "rechazadas", "fallidas")
    list_filter = ("estado", "corredor")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
