from django.urls import path

from . import views

app_name = 'accommodations'

urlpatterns = [
    path('', views.accommodation_search_view, name='search'),
    path('list/', views.accommodation_list_view, name='list'),
    path('nearby/', views.nearby_accommodations_view, name='nearby'),
    path('compare/', views.compare_accommodations_view, name='compare'),
    path('map/', views.accommodation_map_view, name='map'),
    path('favourites/', views.favourite_accommodations_view, name='favourites'),
    path('admin-manager/', views.admin_accommodation_manager_view, name='admin_manager'),
    path('detail/<slug:slug>/', views.accommodation_detail_view, name='detail'),
    # JSON APIs
    path('api/search/', views.api_accommodation_search, name='api_search'),
    path('api/nearby/', views.api_nearby_accommodations, name='api_nearby'),
    path('api/recommend/', views.api_recommend_accommodations, name='api_recommend'),
    path('api/compare/', views.api_compare_accommodations, name='api_compare'),
    path('api/favourite/toggle/', views.api_toggle_favourite_accommodation, name='api_toggle_favourite'),
    path('api/trip/<int:trip_id>/stays/', views.api_trip_stays, name='api_trip_stays'),
]
