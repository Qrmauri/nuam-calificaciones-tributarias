"""URLconf de prueba: agrega rutas sin ninguna protección propia."""
from django.http import HttpResponse
from django.urls import path

from config.urls import handler403, urlpatterns as actuales  # noqa: F401


def abierta(request):
    return HttpResponse("contenido interno")


urlpatterns = [*actuales, path("nueva-sin-nombre/", abierta), path("nueva/", abierta, name="nueva-con-nombre")]
