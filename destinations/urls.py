from django.urls import path
from . import views, trip_views, admin_map_views

app_name = 'destinations'

urlpatterns = [
    path('map/', views.kerala_interactive_map_view, name='kerala_map'),
    # Multi-Day Trip Planner & Route Optimizer (Phase 2)
    path('trips/', trip_views.my_trips_dashboard_view, name='trips_dashboard'),
    path('trips/new/', trip_views.trip_planner_form_view, name='trip_create'),
    path('trips/<int:trip_id>/', trip_views.trip_detail_view, name='trip_detail'),
    path('trips/<int:trip_id>/edit/', trip_views.trip_planner_form_view, name='trip_edit'),
    path('trips/<int:trip_id>/delete/', trip_views.trip_delete_view, name='trip_delete'),
    path('trips/<int:trip_id>/clone/', trip_views.trip_clone_view, name='trip_clone'),
    path('trips/<int:trip_id>/mutate/', trip_views.trip_mutate_view, name='trip_mutate'),
    path('trips/<int:trip_id>/print/', trip_views.trip_print_view, name='trip_print'),
    path('trips/<int:trip_id>/pdf/', trip_views.trip_pdf_view, name='trip_pdf'),
    path('trips/<int:trip_id>/share/', trip_views.trip_share_manage_view, name='trip_share_manage'),
    path('trips/share/<str:token>/', trip_views.shared_trip_public_view, name='trip_share_public'),
    # Admin Map Management
    path('admin/map-manager/', admin_map_views.admin_map_management_view, name='admin_map_manager'),
    path('admin/map-manager/update-coords/', admin_map_views.admin_update_coordinates_api, name='admin_update_coords'),
    # Map & Trip JSON APIs
    path('api/districts-geojson/', views.api_districts_geojson, name='api_districts_geojson'),
    path('api/autocomplete/', views.api_autocomplete, name='api_autocomplete'),
    path('api/smart-search/', views.api_smart_search, name='api_smart_search'),
    path('api/review/add/', views.api_add_review, name='api_add_review'),
    path('api/favorite/toggle/', views.api_toggle_favorite, name='api_toggle_favorite'),
    path('api/destinations/', views.api_destinations_list, name='api_destinations_list'),
    path('api/nearby/', views.api_nearby_destinations, name='api_nearby_destinations'),
    path('api/nearby-places/', views.api_nearby_places_discovery, name='api_nearby_places'),
    path('api/transport-hubs/', views.api_nearest_transport_hubs, name='api_nearest_transport_hubs'),
    path('api/route/', views.api_route_proxy, name='api_route_proxy'),
    path('api/trip/save/', views.api_save_trip, name='api_save_trip'),
    path('api/trip/list/', views.api_list_trips, name='api_list_trips'),
    path('api/trip/<int:trip_id>/', trip_views.api_trip_detail_json, name='api_trip_detail'),
    path('thiruvananthapuram/', views.district_destinations_view, {'district_slug': 'thiruvananthapuram'}, name='thiruvananthapuram_list'),
    path('kollam/', views.district_destinations_view, {'district_slug': 'kollam'}, name='kollam_list'),
    path('pathanamthitta/', views.district_destinations_view, {'district_slug': 'pathanamthitta'}, name='pathanamthitta_list'),
    path('alappuzha/', views.district_destinations_view, {'district_slug': 'alappuzha'}, name='alappuzha_list'),
    path('kottayam/', views.district_destinations_view, {'district_slug': 'kottayam'}, name='kottayam_list'),
    path('idukki/', views.district_destinations_view, {'district_slug': 'idukki'}, name='idukki_list'),
    path('ernakulam/', views.district_destinations_view, {'district_slug': 'ernakulam'}, name='ernakulam_list'),
    path('thrissur/', views.district_destinations_view, {'district_slug': 'thrissur'}, name='thrissur_list'),
    path('palakkad/', views.district_destinations_view, {'district_slug': 'palakkad'}, name='palakkad_list'),
    path('malappuram/', views.district_destinations_view, {'district_slug': 'malappuram'}, name='malappuram_list'),
    path('kozhikode/', views.district_destinations_view, {'district_slug': 'kozhikode'}, name='kozhikode_list'),
    path('wayanad/', views.district_destinations_view, {'district_slug': 'wayanad'}, name='wayanad_list'),
    path('kannur/', views.district_destinations_view, {'district_slug': 'kannur'}, name='kannur_list'),
    path('kasaragod/', views.district_destinations_view, {'district_slug': 'kasaragod'}, name='kasaragod_list'),
    path('<slug:district_slug>/', views.district_destinations_view, name='district_list'),
    path('<slug:district_slug>/<slug:slug>/', views.destination_detail_view, name='destination_detail'),
]
