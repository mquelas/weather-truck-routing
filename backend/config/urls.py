from django.urls import path

from planner import views

urlpatterns = [
    path("api/trip", views.TripView.as_view()),
    path("api/plan", views.PlanView.as_view()),
    path("api/health", views.health),
]
