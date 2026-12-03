from django.contrib import admin
from .models import (
    HomepageHeroSlide,
    PopularHighlightConfig,
    PortalAnnouncement,
    PortalSettings,
    TouristInquiry,
)


@admin.register(PortalSettings)
class PortalSettingsAdmin(admin.ModelAdmin):
    list_display = ('site_name', 'official_tourism_helpline', 'kerala_helpline', 'emergency_number', 'last_updated_display', 'updated_at')


@admin.register(PortalAnnouncement)
class PortalAnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'is_sample_notice', 'show_in_ticker', 'show_in_notices_panel', 'is_active', 'priority_order', 'published_at')
    list_filter = ('category', 'is_sample_notice', 'show_in_ticker', 'is_active')
    search_fields = ('title', 'summary')
    ordering = ('priority_order', '-published_at')


@admin.register(HomepageHeroSlide)
class HomepageHeroSlideAdmin(admin.ModelAdmin):
    list_display = ('display_order', 'title', 'location_label', 'badge_text', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('title', 'location_label')
    ordering = ('display_order',)


@admin.register(PopularHighlightConfig)
class PopularHighlightConfigAdmin(admin.ModelAdmin):
    list_display = ('display_order', 'title', 'state_label', 'category_label', 'destination', 'is_active')
    list_filter = ('is_active', 'state_label')
    search_fields = ('title', 'state_label', 'category_label')
    ordering = ('display_order',)


@admin.register(TouristInquiry)
class TouristInquiryAdmin(admin.ModelAdmin):
    list_display = ('subject', 'name', 'email', 'category', 'is_resolved', 'created_at')
    list_filter = ('is_resolved', 'category')
    search_fields = ('subject', 'name', 'email', 'message')
