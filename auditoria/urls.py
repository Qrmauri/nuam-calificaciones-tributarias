from django.urls import path
from auditoria import views

app_name = "auditoria"
urlpatterns = [path("", views.listado, name="listado"), path("<int:pk>/", views.detalle, name="detalle")]
