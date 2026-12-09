from django.contrib import admin

from calificaciones.models import Calificacion


@admin.register(Calificacion)
class CalificacionAdmin(admin.ModelAdmin):
    """Solo lectura: los cambios pasan por el mantenedor para quedar en el log."""

    list_display = ("instrumento", "ejercicio", "mercado", "fecha_pago", "secuencia", "corredor", "origen", "estado")
    list_filter = ("origen", "estado", "mercado", "corredor")
    search_fields = ("instrumento",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
