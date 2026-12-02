from django.contrib import admin

from .models import (
    Accommodation,
    AccommodationAvailability,
    AccommodationCategory,
    AccommodationDataSource,
    AccommodationFacility,
    AccommodationImage,
    AccommodationPricing,
    AccommodationRoomType,
    AccommodationVerificationHistory,
    TouristFavouriteAccommodation,
    TripAccommodation,
)


class AccommodationRoomTypeInline(admin.TabularInline):
    model = AccommodationRoomType
    extra = 0
    fields = ('room_category', 'room_name', 'max_occupancy', 'number_of_beds', 'total_rooms_count', 'has_ac', 'has_attached_bathroom')


class AccommodationImageInline(admin.TabularInline):
    model = AccommodationImage
    extra = 0
    fields = ('image', 'image_url', 'caption', 'source_name', 'is_verified_photo')


@admin.register(AccommodationDataSource)
class AccommodationDataSourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'authority_type', 'api_available', 'provides_live_availability', 'is_active', 'last_checked_at')
    list_filter = ('authority_type', 'api_available', 'is_active')
    search_fields = ('name', 'base_url')


@admin.register(AccommodationCategory)
class AccommodationCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'map_marker_group', 'display_order')
    list_filter = ('map_marker_group',)
    prepopulated_fields = {'slug': ('name',)}


@admin.register(AccommodationFacility)
class AccommodationFacilityAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'is_accessibility_feature')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Accommodation)
class AccommodationAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'district', 'provider_name', 'verification_status', 'last_verified_date', 'source_name')
    list_filter = ('verification_status', 'category', 'district', 'is_family_friendly', 'is_wheelchair_accessible')
    search_fields = ('name', 'locality', 'full_address', 'provider_name', 'source_name')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [AccommodationRoomTypeInline, AccommodationImageInline]
    readonly_fields = ('created_at', 'updated_at')


@admin.register(AccommodationRoomType)
class AccommodationRoomTypeAdmin(admin.ModelAdmin):
    list_display = ('accommodation', 'room_name', 'room_category', 'max_occupancy', 'number_of_beds', 'has_ac')
    list_filter = ('room_category', 'has_ac', 'has_attached_bathroom')
    search_fields = ('accommodation__name', 'room_name')


@admin.register(AccommodationPricing)
class AccommodationPricingAdmin(admin.ModelAdmin):
    list_display = ('room_type', 'published_price', 'price_basis', 'price_nature', 'meal_inclusion', 'is_current', 'last_updated_date')
    list_filter = ('price_basis', 'price_nature', 'meal_inclusion', 'is_current')


@admin.register(AccommodationAvailability)
class AccommodationAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('accommodation', 'availability_mode', 'is_live_api_verified', 'last_checked_at')
    list_filter = ('availability_mode', 'is_live_api_verified')


@admin.register(TouristFavouriteAccommodation)
class TouristFavouriteAccommodationAdmin(admin.ModelAdmin):
    list_display = ('user', 'accommodation', 'created_at')
    search_fields = ('user__username', 'accommodation__name')


@admin.register(TripAccommodation)
class TripAccommodationAdmin(admin.ModelAdmin):
    list_display = ('trip', 'accommodation', 'check_in_date', 'check_out_date', 'nights_count', 'rooms_count', 'pricing_scope', 'entered_cost')
    list_filter = ('pricing_scope',)


@admin.register(AccommodationVerificationHistory)
class AccommodationVerificationHistoryAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'entity_type', 'entity_label', 'old_status', 'new_status', 'changed_by')
    list_filter = ('entity_type', 'new_status')
    readonly_fields = ('created_at',)
