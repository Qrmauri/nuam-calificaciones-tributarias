from django.urls import include, path
from django.views.generic import RedirectView

from config.views import live
from cuentas.totp_views import IngresoTOTP as IngresoView
from cuentas.admin_views import administracion
from auditoria.views import listado as log_compatibilidad
from django.contrib.auth.views import LogoutView

handler403 = "cuentas.control_acceso.prohibido"
handler404 = "cuentas.control_acceso.no_encontrado"

urlpatterns = [
    path("salir/", LogoutView.as_view(), name="logout"),
    path("catalogo/", include("catalogo.urls")),
    path("login/", IngresoView.as_view(), name="login"),
    path("log/", log_compatibilidad, name="log"),
    path("admin/", administracion),
    # Con sesión, el ingreso lleva a Mi cuenta.
    path("", RedirectView.as_view(pattern_name="cuentas:ingresar", permanent=False), name="portada"),
    path("health/live/", live, name="health-live"),
    path("cuenta/", include("cuentas.urls")),
    path("calificaciones/", include("calificaciones.urls")),
    path("auditoria/", include("auditoria.urls")),
    path("cargas/", include("cargas.urls")),
]
