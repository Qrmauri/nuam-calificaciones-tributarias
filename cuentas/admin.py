from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from cuentas.models import Corredor, Usuario


@admin.register(Corredor)
class CorredorAdmin(admin.ModelAdmin):
    list_display = ("razon_social", "rut", "activo")
    search_fields = ("razon_social", "rut")


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "rol", "corredor", "is_active", "is_staff")
    list_filter = ("rol", "corredor", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Negocio", {"fields": ("rol", "corredor")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Negocio", {"fields": ("rol", "corredor")}),)
