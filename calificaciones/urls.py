from django.urls import path
from calificaciones import views
from calificaciones import change_views
from calificaciones.adjust_views import ajustar

app_name = "calificaciones"
urlpatterns = [
    path("ajustar/", ajustar, name="ajustar-ingreso"),
    path("<int:pk>/modificar/ajustar/", ajustar, name="ajustar-modificacion"),
    path("ingresar/", views.nuevo, name="ingresar"),
    path("<int:pk>/modificar/", change_views.modificar, name="modificar"),
    path("<int:pk>/modificar/confirmar/", change_views.confirmar_modificacion, name="confirmar-modificacion"),
    path("<int:pk>/anular/", change_views.anular, name="anular"),
    path("<int:pk>/reactivar/", change_views.reactivar, name="reactivar"),
    path("<int:pk>/historial/", change_views.historial, name="historial"),
    path("", views.listado, name="listado"),
    path("nueva/", views.nuevo, name="nuevo"),
    path("confirmar/", views.confirmar, name="confirmar"),
    path("<int:pk>/", views.detalle, name="detalle"),
]
