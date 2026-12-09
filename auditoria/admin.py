from django.contrib import admin

from auditoria.models import LogOperacion


@admin.register(LogOperacion)
class LogOperacionAdmin(admin.ModelAdmin):
    """Solo lectura: el log no se edita ni se elimina desde la aplicación (HU11 esc. 3)."""

    list_display = ("fecha_hora", "usuario", "corredor", "operacion", "calificacion")
    list_filter = ("operacion", "corredor")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
