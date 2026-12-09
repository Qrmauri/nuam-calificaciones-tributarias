from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from calificaciones.views import inicio
from config.views import live

urlpatterns = [
    path("health/live/", live, name="health-live"),
    path("", inicio, name="inicio"),
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("calificaciones/", include("calificaciones.urls")),
    path("log/", include("auditoria.urls")),
    path("cargas/", include("cargas.urls")),
    path("admin/", admin.site.urls),
]
