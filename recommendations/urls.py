from django.urls import path
from . import views

app_name = 'recommendations'

urlpatterns = [
    path('preferences/', views.preferences_view, name='preferences'),
    path('recommendations/', views.recommendations_dashboard_view, name='dashboard'),
    path('trip-suggestor/', views.ai_trip_suggestor_view, name='trip_suggestor'),
    path('chat/', views.chatbot_page_view, name='chatbot'),
    path('admin/analytics/', views.admin_recommendation_analytics_view, name='admin_analytics'),
    path('api/recommendations/', views.api_recommendations_json, name='api_recommendations'),
    path('api/feedback/', views.api_feedback_toggle, name='api_feedback'),
    path('api/chat/', views.api_chatbot_message, name='api_chat'),
]
