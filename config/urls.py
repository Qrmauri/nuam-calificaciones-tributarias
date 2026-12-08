from django.urls import include, path
from django.views.generic import RedirectView

from config.views import live

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="cuentas:cuenta", permanent=False)),
    path("health/live/", live, name="health-live"),
    path("cuenta/", include("cuentas.urls")),
    path("calificaciones/", include("calificaciones.urls")),
    path("auditoria/", include("auditoria.urls")),
    path("cargas/", include("cargas.urls")),
]
