from django.urls import path

from planner import views

urlpatterns = [
    path("api/plan", views.PlanView.as_view()),
    path("api/places", views.PlacesView.as_view()),
    path("api/health", views.health),
]
