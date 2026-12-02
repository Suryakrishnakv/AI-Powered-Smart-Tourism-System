from django.urls import path

from . import views

app_name = 'safety'

urlpatterns = [
    path('weather/', views.weather_dashboard_view, name='weather'),
    path('alerts/', views.travel_alerts_view, name='alerts'),
    path('festivals/', views.festivals_calendar_view, name='festivals'),
    path('festivals/<slug:slug>/', views.festival_detail_view, name='festival_detail'),
    path('emergency/', views.emergency_directory_view, name='emergency'),
    path('sos/', views.sos_assistance_view, name='sos'),
    path('destination/<int:destination_id>/', views.destination_safety_view, name='destination_safety'),
    path('notifications/', views.notifications_view, name='notifications'),
    path('admin-manager/', views.admin_safety_manager_view, name='admin_manager'),
    # JSON APIs
    path('api/weather/current/', views.api_weather_current, name='api_weather_current'),
    path('api/weather/destination/<int:destination_id>/', views.api_weather_destination, name='api_weather_destination'),
    path('api/weather/district/<slug:district_slug>/', views.api_weather_district, name='api_weather_district'),
    path('api/weather/forecast/', views.api_weather_forecast, name='api_weather_forecast'),
    path('api/alerts/', views.api_travel_alerts, name='api_alerts'),
    path('api/festivals/', views.api_festivals_search, name='api_festivals'),
    path('api/festivals/<slug:slug>/', views.api_festival_detail, name='api_festival_detail'),
    path('api/emergency/nearby/', views.api_emergency_nearby, name='api_emergency_nearby'),
    path('api/emergency/directory/', views.api_emergency_directory, name='api_emergency_directory'),
    path('api/sos/', views.api_sos_submit, name='api_sos'),
    path('api/destination/<int:destination_id>/safety/', views.api_destination_safety, name='api_destination_safety'),
    path('api/notifications/', views.api_notifications, name='api_notifications'),
]
