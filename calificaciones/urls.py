from django.urls import path
from calificaciones import views

app_name = "calificaciones"
urlpatterns = [
    path("", views.listado, name="listado"),
    path("nueva/", views.nuevo, name="nuevo"),
    path("confirmar/", views.confirmar, name="confirmar"),
    path("<int:pk>/", views.detalle, name="detalle"),
]
