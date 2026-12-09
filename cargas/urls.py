from django.urls import path

from cargas import views

app_name = "cargas"
urlpatterns = [
    path("", views.subir, name="subir"),
    path("plantilla.csv", views.plantilla, name="plantilla"),
    path("<int:pk>/", views.previsualizacion, name="previsualizacion"),
    path("<int:pk>/confirmar/", views.confirmar, name="confirmar"),
    path("<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("<int:pk>/rechazos.csv", views.rechazos, name="rechazos"),
]
