"""
URL configuration for Smart Tourism Kerala project.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('destinations/', include('destinations.urls')),
    path('ai/', include('recommendations.urls')),
    path('transport/', include('transport.urls')),
    path('stays/', include('accommodations.urls')),
    path('safety/', include('safety.urls')),
    path('analytics/', include('analytics.urls')),
    path('passport/', include('passport.urls')),
    path('', include('core.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
