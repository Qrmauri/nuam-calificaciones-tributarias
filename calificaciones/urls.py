from django.urls import path

from calificaciones import views

app_name = "calificaciones"
urlpatterns = [
    path("", views.consulta, name="consulta"),
    path("ingresar/", views.ingresar, name="ingresar"),
    path("<int:pk>/modificar/", views.modificar, name="modificar"),
    path("<int:pk>/anular/", views.anular, name="anular"),
    path("<int:pk>/historial/", views.historial, name="historial"),
]
