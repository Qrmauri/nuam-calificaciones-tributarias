from django.urls import path

from config.views import live

urlpatterns = [path("health/live/", live, name="health-live")]
