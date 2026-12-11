from django.urls import include, path
from django.views.generic import RedirectView

from config.views import live
from cuentas.views import IngresoView
from cuentas.admin_views import administracion
from auditoria.views import listado as log_compatibilidad

urlpatterns = [
    path("login/", IngresoView.as_view(), name="login"),
    path("log/", log_compatibilidad, name="log"),
    path("admin/", administracion),
    path("", RedirectView.as_view(pattern_name="cuentas:cuenta", permanent=False)),
    path("health/live/", live, name="health-live"),
    path("cuenta/", include("cuentas.urls")),
    path("calificaciones/", include("calificaciones.urls")),
    path("auditoria/", include("auditoria.urls")),
    path("cargas/", include("cargas.urls")),
]
