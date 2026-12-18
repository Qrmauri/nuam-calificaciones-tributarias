from django.contrib.auth.views import LogoutView
from django.urls import path

from cuentas.views import IngresoView, cuenta, mi_corredor, verificar_otp, reenviar_otp
from cuentas import admin_views

app_name = "cuentas"
urlpatterns = [
    path("ingresar/", IngresoView.as_view(), name="ingresar"),
    path("verificar/", verificar_otp, name="verificar-otp"),
    path("verificar/reenviar/", reenviar_otp, name="reenviar-otp"),
    path("salir/", LogoutView.as_view(), name="salir"),
    path("", cuenta, name="cuenta"),
    path("mi-corredor/", mi_corredor, name="mi-corredor"),
    path("administracion/", admin_views.administracion, name="administracion"),
    path("administracion/corredor/", admin_views.seleccionar_corredor, name="seleccionar-corredor"),
    path("administracion/usuarios/", admin_views.usuarios, name="usuarios"),
    path("administracion/usuarios/nuevo/", admin_views.usuario_form, name="usuario-nuevo"),
    path("administracion/usuarios/<int:pk>/", admin_views.usuario_form, name="usuario-editar"),
    path("administracion/usuarios/<int:pk>/clave/", admin_views.usuario_clave, name="usuario-clave"),
    path("administracion/corredores/", admin_views.corredores, name="corredores"),
    path("administracion/corredores/nuevo/", admin_views.corredor_form, name="corredor-nuevo"),
    path("administracion/corredores/<int:pk>/", admin_views.corredor_form, name="corredor-editar"),
]
