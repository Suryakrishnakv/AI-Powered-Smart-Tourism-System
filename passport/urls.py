from django.urls import path
from . import views

app_name = 'passport'

urlpatterns = [
    path('', views.passport_dashboard_view, name='dashboard'),
    path('leaderboard/', views.passport_leaderboard_view, name='leaderboard'),
    path('api/checkin/', views.api_passport_checkin, name='api_checkin'),
]
