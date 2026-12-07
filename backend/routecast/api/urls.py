from django.urls import path

from routecast.api import views

urlpatterns = [
    path("health/", views.health, name="health"),
]
