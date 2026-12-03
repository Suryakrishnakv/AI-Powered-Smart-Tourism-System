from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('experiences/', views.experiences_view, name='experiences'),
    path('plan-your-visit/', views.plan_your_visit_view, name='plan_visit'),
    path('helpline/', views.helpline_view, name='helpline'),
    path('contact/', views.contact_view, name='contact'),
    path('privacy-policy/', views.privacy_policy_view, name='privacy'),
    path('terms/', views.terms_view, name='terms'),
    path('accessibility/', views.accessibility_view, name='accessibility'),
    path('disclaimer/', views.disclaimer_view, name='disclaimer'),
    path('help/', views.help_support_view, name='help_support'),
    path('manifest.webmanifest', views.pwa_manifest_view, name='manifest'),
    path('sw.js', views.pwa_service_worker_view, name='sw'),
    path('offline/', views.offline_library_view, name='offline'),
]
