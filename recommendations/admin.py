from django.contrib import admin
from .models import (
    ChatMessage,
    ChatSession,
    RecommendationConfig,
    RecommendationHistory,
    TouristFeedback,
    TouristPreference,
)


@admin.register(TouristPreference)
class TouristPreferenceAdmin(admin.ModelAdmin):
    list_display = ('user', 'travel_type', 'budget_tier', 'duration_tier', 'distance_preference', 'preferred_season', 'updated_at')
    search_fields = ('user__username', 'starting_location_name')
    list_filter = ('travel_type', 'budget_tier', 'duration_tier', 'preferred_season')


@admin.register(RecommendationConfig)
class RecommendationConfigAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'is_active', 'weight_interest', 'weight_category',
        'weight_distance', 'weight_budget', 'weight_season', 'weight_accessibility', 'updated_at',
    )


@admin.register(RecommendationHistory)
class RecommendationHistoryAdmin(admin.ModelAdmin):
    list_display = ('user', 'destination', 'score', 'section_tag', 'created_at')
    list_filter = ('section_tag', 'created_at')
    search_fields = ('user__username', 'destination__name')


@admin.register(TouristFeedback)
class TouristFeedbackAdmin(admin.ModelAdmin):
    list_display = ('user', 'destination', 'feedback_type', 'created_at')
    list_filter = ('feedback_type', 'created_at')
    search_fields = ('user__username', 'destination__name')


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'session_key', 'updated_at')
    search_fields = ('title', 'user__username')


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ('session', 'sender', 'provider_used', 'is_grounded', 'created_at')
    list_filter = ('sender', 'provider_used', 'is_grounded')
