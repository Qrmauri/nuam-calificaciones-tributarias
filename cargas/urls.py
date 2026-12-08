from django.urls import path
from cargas import views

app_name = "cargas"
urlpatterns = [
    path("", views.listado, name="listado"),
    path("nueva/", views.nueva, name="nueva"),
    path("plantilla/<str:tipo>/", views.descargar_plantilla, name="plantilla"),
    path("<uuid:carga_id>/", views.detalle, name="detalle"),
    path("<uuid:carga_id>/filas/<int:numero>/", views.fila_detalle, name="fila"),
    path("<uuid:carga_id>/confirmar/", views.confirmar, name="confirmar"),
    path("<uuid:carga_id>/cancelar/", views.cancelar, name="cancelar"),
    path("<uuid:carga_id>/rechazos/", views.rechazos, name="rechazos"),
]
