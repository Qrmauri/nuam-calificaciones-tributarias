from django.urls import path
from catalogo import views

app_name = "catalogo"
urlpatterns = [path("", views.listado, name="listado"), path("<int:pk>/", views.editar, name="editar")]
