from django.contrib.auth.views import LogoutView
from django.urls import path

from cuentas.views import IngresoView, cuenta, mi_corredor

app_name = "cuentas"
urlpatterns = [
    path("ingresar/", IngresoView.as_view(), name="ingresar"),
    path("salir/", LogoutView.as_view(), name="salir"),
    path("", cuenta, name="cuenta"),
    path("mi-corredor/", mi_corredor, name="mi-corredor"),
]
