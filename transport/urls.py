from django.urls import path

from . import views

app_name = 'transport'

urlpatterns = [
    path('search/', views.transport_search_view, name='search'),
    path('how-to-reach/', views.how_to_reach_view, name='how_to_reach_default'),
    path('how-to-reach/<int:destination_id>/', views.how_to_reach_view, name='how_to_reach'),
    path('nearby-hubs/', views.nearby_hubs_view, name='nearby_hubs'),
    path('journey-planner/', views.multimodal_journey_view, name='multimodal_planner'),
    path('expense-calculator/', views.transport_expense_calculator_view, name='expense_calculator'),
    path('admin-manager/', views.admin_transport_manager_view, name='admin_manager'),
    # JSON APIs
    path('api/hubs/search/', views.api_hubs_search, name='api_hubs_search'),
    path('api/hubs/nearest/', views.api_nearest_hubs, name='api_nearest_hubs'),
    path('api/destination/<int:destination_id>/connectivity/', views.api_destination_connectivity, name='api_destination_connectivity'),
    path('api/bus/routes/', views.api_bus_routes_search, name='api_bus_routes'),
    path('api/rail/connectivity/', views.api_rail_connectivity, name='api_rail_connectivity'),
    path('api/airports/connectivity/', views.api_airport_connectivity, name='api_airport_connectivity'),
    path('api/journey/plan/', views.api_multimodal_plan, name='api_multimodal_plan'),
    path('api/fare/estimate/', views.api_fare_estimate, name='api_fare_estimate'),
    path('api/trip/<int:trip_id>/segments/', views.api_trip_segments, name='api_trip_segments'),
]
