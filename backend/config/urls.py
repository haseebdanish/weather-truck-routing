from django.urls import path

from trips import views

urlpatterns = [
    path("api/plan", views.plan),
    path("api/heatmap", views.heatmap),
]
