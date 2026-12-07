from django.urls import path

from routecast.api import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("geocode/", views.GeocodeView.as_view(), name="geocode"),
    path("trips/", views.TripCreateView.as_view(), name="trip-create"),
    path("trips/<uuid:trip_id>/", views.TripDetailView.as_view(), name="trip-detail"),
    path("trips/<uuid:trip_id>/heatmap/", views.TripHeatmapView.as_view(), name="trip-heatmap"),
]
