from django.urls import path

from . import views

app_name = 'analytics'

urlpatterns = [
    path('', views.admin_dashboard_view, name='dashboard'),
    path('kerala/', views.kerala_analytics_view, name='kerala_analytics'),
    path('map/', views.admin_unified_map_view, name='admin_map'),
    path('data-quality/', views.data_quality_center_view, name='data_quality'),
    path('reports/', views.reports_hub_view, name='reports'),
    path('geography/', views.geography_coverage_view, name='geography_coverage'),
    path('national-progress/', views.national_progress_dashboard_view, name='national_progress'),
    path('gallery-coverage/', views.gallery_coverage_dashboard_view, name='gallery_coverage'),
    path('andhra-pradesh/', views.andhra_pradesh_admin_dashboard_view, name='ap_dashboard'),
    path('andhra-pradesh/export/', views.export_ap_inventory_csv_view, name='ap_export_csv'),
    path('export/', views.export_report_download_view, name='export_report'),
    path('health/', views.system_health_view, name='system_health'),
    path('api/summary/', views.api_analytics_summary, name='api_summary'),
]
