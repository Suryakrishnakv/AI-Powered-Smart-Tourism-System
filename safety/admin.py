from django.contrib import admin

from .models import (
    DestinationSafetyNotice,
    EmergencyContact,
    EmergencyService,
    FestivalEvent,
    SOSAlert,
    SafetyVerificationHistory,
    TourismNotification,
    TouristNotificationPreference,
    TravelAlert,
    WeatherForecastCache,
    WeatherObservation,
)


@admin.register(WeatherForecastCache)
class WeatherForecastCacheAdmin(admin.ModelAdmin):
    list_display = ('location_name', 'current_temp_c', 'weather_label', 'issued_at', 'fetched_at', 'expires_at')
    search_fields = ('location_name', 'location_key')


@admin.register(WeatherObservation)
class WeatherObservationAdmin(admin.ModelAdmin):
    list_display = ('location_name', 'temperature_c', 'weather_label', 'precipitation_mm', 'recorded_at')


@admin.register(TravelAlert)
class TravelAlertAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'severity', 'affected_district', 'verification_status', 'valid_until', 'is_active')
    list_filter = ('verification_status', 'category', 'severity', 'affected_district')
    search_fields = ('title', 'area_description', 'source_name')


@admin.register(FestivalEvent)
class FestivalEventAdmin(admin.ModelAdmin):
    list_display = ('name', 'district', 'category', 'start_date', 'dates_confirmed', 'verification_status', 'last_verified_date')
    list_filter = ('verification_status', 'category', 'district', 'dates_confirmed')
    search_fields = ('name', 'location_name', 'organizing_authority')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(EmergencyService)
class EmergencyServiceAdmin(admin.ModelAdmin):
    list_display = ('organization_name', 'category', 'district', 'phone_number', 'verification_status', 'last_verified_date')
    list_filter = ('verification_status', 'category', 'is_statewide_helpline', 'district')
    search_fields = ('organization_name', 'phone_number', 'locality')


@admin.register(EmergencyContact)
class EmergencyContactAdmin(admin.ModelAdmin):
    list_display = ('contact_name', 'user', 'relationship', 'phone_number', 'is_primary')


@admin.register(SOSAlert)
class SOSAlertAdmin(admin.ModelAdmin):
    list_display = ('user', 'location_source', 'recipient_label', 'user_confirmed', 'external_dispatch_claimed', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(DestinationSafetyNotice)
class DestinationSafetyNoticeAdmin(admin.ModelAdmin):
    list_display = ('title', 'terrain_type', 'destination', 'requires_authorized_guide', 'verification_status', 'valid_until')
    list_filter = ('verification_status', 'terrain_type', 'requires_authorized_guide')


@admin.register(TouristNotificationPreference)
class TouristNotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ('user', 'in_app_enabled', 'email_enabled', 'notify_weather_warnings', 'notify_closures')


@admin.register(TourismNotification)
class TourismNotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'category', 'title', 'is_read', 'created_at')
    list_filter = ('category', 'is_read')


@admin.register(SafetyVerificationHistory)
class SafetyVerificationHistoryAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'entity_type', 'entity_label', 'old_status', 'new_status', 'changed_by')
    readonly_fields = ('created_at',)
