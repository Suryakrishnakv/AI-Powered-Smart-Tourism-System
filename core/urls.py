from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('manifest.webmanifest', views.pwa_manifest_view, name='manifest'),
    path('sw.js', views.pwa_service_worker_view, name='sw'),
    path('offline/', views.offline_library_view, name='offline'),
]
