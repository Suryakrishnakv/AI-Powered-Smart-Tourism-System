from django.contrib import admin
from django import forms
from django.utils import timezone
from django.utils.html import format_html
from django.db.models import Count
from .models import (
    AttractionSite,
    Category,
    City,
    CoordinateAuditLog,
    Country,
    Destination,
    DestinationEntryFee,
    DestinationImage,
    ImportBatch,
    StateProgress,
    DistrictDiscoveryAudit,
    DestinationOperatingSchedule,
    DestinationPermit,
    DestinationReview,
    District,
    FavoriteDestination,
    MapApiCache,
    SavedTrip,
    SavedTripStop,
    StateOrUT,
    TourismRegion,
    TransportHub,
    TripShare,
)
from core.models import VerificationStatus


class DestinationImageInline(admin.TabularInline):
    model = DestinationImage
    extra = 1
    readonly_fields = ('preview_thumb',)
    fields = (
        'preview_thumb', 'image', 'image_url', 'title', 'caption', 'alt_text',
        'display_order', 'is_primary', 'is_verified', 'source_name', 'source_url',
        'license_info', 'photographer_attribution',
    )

    def preview_thumb(self, obj):
        if obj and obj.pk and obj.display_image_url:
            return format_html('<img src="{}" style="height:48px;width:72px;object-fit:cover;border-radius:6px;" />', obj.display_image_url)
        return '—'
    preview_thumb.short_description = 'Preview'


class GalleryStatusFilter(admin.SimpleListFilter):
    title = 'Gallery Coverage Status'
    parameter_name = 'gallery_status'

    def lookups(self, request, model_admin):
        return (
            ('missing', 'Missing Images (0)'),
            ('single', 'Single Image Only (1)'),
            ('incomplete', 'Incomplete Gallery (< 3 verified)'),
            ('complete', 'Complete Gallery (3+ verified)'),
        )

    def queryset(self, request, queryset):
        qs = queryset.annotate(_gal_cnt=Count('gallery_images', distinct=True))
        if self.value() == 'missing':
            return qs.filter(_gal_cnt=0, main_image='', main_image_url='')
        if self.value() == 'single':
            return qs.filter(_gal_cnt=1)
        if self.value() == 'incomplete':
            return qs.filter(_gal_cnt__lt=3)
        if self.value() == 'complete':
            return qs.filter(_gal_cnt__gte=3)
        return queryset


class DestinationReviewInline(admin.TabularInline):
    model = DestinationReview
    extra = 0
    readonly_fields = ('user', 'rating', 'created_at')
    fields = ('user', 'rating', 'title', 'comment', 'is_approved', 'created_at')


class MissingCoordinatesFilter(admin.SimpleListFilter):
    title = 'GPS Coordinates Status'
    parameter_name = 'has_gps'

    def lookups(self, request, model_admin):
        return (
            ('missing', 'Missing GPS Coordinates'),
            ('valid', 'Valid GPS Coordinates'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'missing':
            return queryset.filter(latitude__isnull=True) | queryset.filter(longitude__isnull=True)
        if self.value() == 'valid':
            return queryset.exclude(latitude__isnull=True).exclude(longitude__isnull=True)
        return queryset


class DuplicateRecordsFilter(admin.SimpleListFilter):
    title = 'Duplicate Detection'
    parameter_name = 'duplicates'

    def lookups(self, request, model_admin):
        return (
            ('possible', 'Possible Duplicate Names / Coordinates'),
        )

    def queryset(self, request, queryset):
        if self.value() == 'possible':
            dup_names = (
                Destination.objects.values('name')
                .annotate(name_count=Count('id'))
                .filter(name_count__gt=1)
                .values_list('name', flat=True)
            )
            dup_coords = (
                Destination.objects.values('latitude', 'longitude')
                .annotate(coord_count=Count('id'))
                .filter(coord_count__gt=1)
            )
            dup_coord_q = queryset.none()
            for item in dup_coords:
                dup_coord_q = dup_coord_q | queryset.filter(
                    latitude=item['latitude'], longitude=item['longitude']
                )
            return queryset.filter(name__in=dup_names) | dup_coord_q
        return queryset


class DistrictTourismCoverageFilter(admin.SimpleListFilter):
    title = 'Tourism Destination Coverage'
    parameter_name = 'has_dests'

    def lookups(self, request, model_admin):
        return (
            ('covered', 'Has Destinations (> 0)'),
            ('empty', 'No Destinations Yet (0)'),
        )

    def queryset(self, request, queryset):
        qs = queryset.annotate(_dest_cnt=Count('destinations'))
        if self.value() == 'covered':
            return qs.filter(_dest_cnt__gt=0)
        if self.value() == 'empty':
            return qs.filter(_dest_cnt=0)
        return queryset


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'state', 'district_code', 'headquarters',
        'destination_count', 'verification_status', 'requires_additional_research', 'last_verified_date', 'is_active',
    )
    search_fields = ('name', 'former_names', 'headquarters', 'district_code', 'state__name', 'source_name', 'research_notes')
    list_filter = ('state', 'verification_status', 'requires_additional_research', DistrictTourismCoverageFilter, 'is_active')
    list_select_related = ('state',)
    prepopulated_fields = {'slug': ('name',)}
    actions = ['mark_districts_verified', 'mark_districts_pending']

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_dest_count=Count('destinations'))

    def destination_count(self, obj):
        return getattr(obj, '_dest_count', obj.destinations.count())
    destination_count.short_description = 'Destinations'
    destination_count.admin_order_field = '_dest_count'

    @admin.action(description='Mark selected districts as VERIFIED')
    def mark_districts_verified(self, request, queryset):
        queryset.update(verification_status=VerificationStatus.VERIFIED, last_verified_date=timezone.localdate())

    @admin.action(description='Mark selected districts as PENDING verification')
    def mark_districts_pending(self, request, queryset):
        queryset.update(verification_status=VerificationStatus.PENDING)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'icon')
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'district', 'category', 'attraction_type', 'gallery_image_count', 'village_locality',
        'latitude', 'longitude', 'verification_status', 'last_verified_date', 'is_featured'
    )
    search_fields = ('name', 'alternative_name', 'local_language_name', 'village_locality', 'full_address', 'source_name', 'permit_requirements')
    list_filter = ('district', 'category', 'attraction_type', GalleryStatusFilter, 'verification_status', MissingCoordinatesFilter, DuplicateRecordsFilter, 'is_featured')

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_gallery_cnt=Count('gallery_images', distinct=True))

    def gallery_image_count(self, obj):
        return getattr(obj, '_gallery_cnt', obj.gallery_images.count())
    gallery_image_count.short_description = 'Gallery Photos'
    gallery_image_count.admin_order_field = '_gallery_cnt'
    prepopulated_fields = {'slug': ('name',)}
    inlines = [DestinationImageInline, DestinationReviewInline]
    actions = ['mark_as_verified', 'mark_as_pending', 'mark_as_expired', 'update_verification_date_today']

    fieldsets = (
        ("Basic Destination Information", {
            'fields': ('name', 'alternative_name', 'local_language_name', 'slug', 'state', 'district', 'city', 'tourism_region', 'category', 'subcategory', 'attraction_type', 'short_description', 'detailed_description', 'tourist_significance', 'is_featured')
        }),
        ("Location & Verified GPS Coordinates", {
            'fields': ('village_locality', 'full_address', 'latitude', 'longitude'),
            'description': "Coordinates must be strictly verified within official state and district boundaries."
        }),
        ("Transport & Nearby Connectivity", {
            'fields': ('nearest_railway_station', 'nearest_airport', 'how_to_reach', 'nearby_places_text')
        }),
        ("Photography & Media", {
            'fields': ('main_image', 'main_image_url', 'image_caption', 'image_attribution')
        }),
        ("Visitor Information, Permits & Timings", {
            'fields': (
                'available_activities', 'entry_fee', 'opening_hours',
                'weekly_closing_day', 'expected_visit_duration', 'best_time_to_visit',
                'permit_requirements', 'visitor_guidelines', 'safety_instructions', 'accessibility_info'
            )
        }),
        ("Official Contact Channels", {
            'fields': ('contact_info', 'official_website', 'official_email')
        }),
        ("Data Verification Provenance", {
            'fields': ('source_name', 'source_url', 'research_source_urls', 'verification_status', 'last_verified_date', 'valid_until', 'verified_by')
        }),
    )

    class Media:
        css = {
            'all': ('https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',)
        }
        js = (
            'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
            'admin/js/map_picker.js',
        )

    @admin.action(description="Mark selected destinations as VERIFIED (set date to today)")
    def mark_as_verified(self, request, queryset):
        queryset.update(
            verification_status=VerificationStatus.VERIFIED,
            last_verified_date=timezone.now().date(),
            verified_by=request.user,
        )

    @admin.action(description="Mark selected destinations as PENDING verification")
    def mark_as_pending(self, request, queryset):
        queryset.update(verification_status=VerificationStatus.PENDING)

    @admin.action(description="Mark selected destinations as EXPIRED (Requires Re-verification)")
    def mark_as_expired(self, request, queryset):
        queryset.update(verification_status=VerificationStatus.EXPIRED)

    @admin.action(description="Update Last Verified Date to Today")
    def update_verification_date_today(self, request, queryset):
        queryset.update(last_verified_date=timezone.now().date(), verified_by=request.user)

    def get_urls(self):
        from django.urls import path
        urls = super().get_urls()
        custom_urls = [
            path(
                'audit-report/',
                self.admin_site.admin_view(self.audit_report_view),
                name='destinations_destination_audit_report',
            ),
        ]
        return custom_urls + urls

    def audit_report_view(self, request):
        from django.shortcuts import render
        from .audit import build_destination_audit_report

        district_slug = request.GET.get('district', '').strip()
        verification_status = request.GET.get('verification_status', '').strip()
        issue_type = request.GET.get('issue_type', 'all').strip()

        report = build_destination_audit_report(
            district_slug=district_slug,
            verification_status=verification_status,
            issue_type=issue_type,
        )
        context = {
            **self.admin_site.each_context(request),
            'title': 'Kerala Destinations Complete Data Quality Audit Report',
            'opts': self.model._meta,
            'report': report,
        }
        return render(request, 'admin/destinations/destination/audit_report.html', context)


@admin.register(DestinationReview)
class DestinationReviewAdmin(admin.ModelAdmin):
    list_display = ('destination', 'user', 'rating', 'title', 'is_approved', 'created_at')
    list_filter = ('rating', 'is_approved', 'created_at')
    search_fields = ('destination__name', 'user__username', 'comment', 'title')
    actions = ['approve_reviews', 'reject_reviews']

    @admin.action(description="Approve selected reviews for public display")
    def approve_reviews(self, request, queryset):
        queryset.update(is_approved=True)

    @admin.action(description="Hide / Reject selected reviews")
    def reject_reviews(self, request, queryset):
        queryset.update(is_approved=False)


class SavedTripStopInline(admin.TabularInline):
    model = SavedTripStop
    extra = 0
    ordering = ('stop_order',)


@admin.register(SavedTrip)
class SavedTripAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'total_distance_km', 'estimated_duration_min', 'is_public', 'created_at')
    search_fields = ('title', 'user__username', 'notes')
    list_filter = ('is_public', 'created_at')
    inlines = [SavedTripStopInline]


@admin.register(DestinationImage)
class DestinationImageAdmin(admin.ModelAdmin):
    list_display = (
        'preview_thumb', 'destination', 'title', 'display_order',
        'is_primary', 'is_verified', 'source_name', 'photographer_attribution', 'updated_at',
    )
    list_editable = ('display_order', 'is_primary', 'is_verified')
    list_filter = ('is_primary', 'is_verified', 'source_name', 'destination__state')
    search_fields = ('destination__name', 'title', 'caption', 'photographer_attribution', 'image_url')
    autocomplete_fields = ('destination',)
    readonly_fields = ('preview_thumb', 'created_at', 'updated_at')
    actions = ['verify_selected_images', 'mark_selected_pending', 'promote_to_primary']

    def preview_thumb(self, obj):
        if obj and obj.display_image_url:
            return format_html('<img src="{}" style="height:44px;width:68px;object-fit:cover;border-radius:6px;" />', obj.display_image_url)
        return '—'
    preview_thumb.short_description = 'Preview'

    @admin.action(description='Verify selected gallery images')
    def verify_selected_images(self, request, queryset):
        queryset.update(is_verified=True)

    @admin.action(description='Mark selected images as pending verification')
    def mark_selected_pending(self, request, queryset):
        queryset.update(is_verified=False)

    @admin.action(description='Set selected image as Primary Thumbnail')
    def promote_to_primary(self, request, queryset):
        for img in queryset:
            img.is_primary = True
            img.save()


@admin.register(DestinationOperatingSchedule)
class DestinationOperatingScheduleAdmin(admin.ModelAdmin):
    list_display = (
        'destination', 'opening_time', 'closing_time', 'last_entry_time',
        'weekly_closed_days', 'is_temporarily_closed', 'is_verified', 'last_verified_date',
    )
    list_filter = ('is_verified', 'is_temporarily_closed', 'weekly_closed_days')
    search_fields = ('destination__name', 'destination__district__name', 'weekly_closed_days')
    readonly_fields = ('change_log', 'updated_at', 'updated_by')

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        if change and form.changed_data:
            stamp = timezone.now().strftime('%Y-%m-%d %H:%M')
            entry = f"[{stamp} by {request.user.username}] Modified: {', '.join(form.changed_data)}"
            obj.change_log = f"{entry}\n{obj.change_log}".strip()
        super().save_model(request, obj, form, change)


@admin.register(DestinationPermit)
class DestinationPermitAdmin(admin.ModelAdmin):
    list_display = ('destination', 'permit_required', 'requires_advance_booking', 'issuing_authority', 'fee_status', 'last_verified_date')
    list_filter = ('permit_required', 'requires_advance_booking', 'fee_status')
    search_fields = ('destination__name', 'permit_name', 'issuing_authority')


@admin.register(DestinationEntryFee)
class DestinationEntryFeeAdmin(admin.ModelAdmin):
    list_display = ('destination', 'adult_fee', 'child_fee', 'fee_status', 'last_verified_date')
    list_filter = ('fee_status',)
    search_fields = ('destination__name', 'fee_notes')


@admin.register(TransportHub)
class TransportHubAdmin(admin.ModelAdmin):
    list_display = ('name', 'district', 'hub_type', 'code', 'verification_status', 'last_verified_date')
    list_filter = ('hub_type', 'verification_status', 'district')
    search_fields = ('name', 'code', 'address', 'district__name')


@admin.register(CoordinateAuditLog)
class CoordinateAuditLogAdmin(admin.ModelAdmin):
    list_display = ('destination', 'old_latitude', 'old_longitude', 'new_latitude', 'new_longitude', 'changed_by', 'created_at')
    search_fields = ('destination__name', 'reason', 'source')
    readonly_fields = ('destination', 'changed_by', 'old_latitude', 'old_longitude', 'new_latitude', 'new_longitude', 'reason', 'source', 'created_at')


@admin.register(TripShare)
class TripShareAdmin(admin.ModelAdmin):
    list_display = ('trip', 'token', 'is_active', 'expires_at', 'revoked_at', 'created_at')
    list_filter = ('is_active',)


@admin.register(FavoriteDestination)
class FavoriteDestinationAdmin(admin.ModelAdmin):
    list_display = ('user', 'destination', 'created_at')


@admin.register(MapApiCache)
class MapApiCacheAdmin(admin.ModelAdmin):
    list_display = ('endpoint_type', 'provider', 'expires_at', 'created_at')
    list_filter = ('provider', 'endpoint_type')


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ('name', 'iso_code', 'iso3_code', 'capital', 'verification_status')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(StateOrUT)
class StateOrUTAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'region_type', 'capital', 'district_count', 'verification_status', 'last_verified_date', 'is_active')
    list_filter = ('region_type', 'verification_status', 'is_active')
    search_fields = ('name', 'code', 'capital')
    prepopulated_fields = {'slug': ('name',)}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_dist_count=Count('districts'))

    def district_count(self, obj):
        return getattr(obj, '_dist_count', obj.districts.count())
    district_count.short_description = 'Districts'
    district_count.admin_order_field = '_dist_count'


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ('name', 'locality_type', 'state', 'district', 'is_major_hub', 'verification_status')
    list_filter = ('locality_type', 'state', 'is_major_hub', 'verification_status')
    search_fields = ('name', 'state__name', 'district__name')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(TourismRegion)
class TourismRegionAdmin(admin.ModelAdmin):
    list_display = ('name', 'state', 'district', 'verification_status', 'is_active')
    list_filter = ('state', 'verification_status', 'is_active')
    search_fields = ('name', 'state__name', 'district__name')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(AttractionSite)
class AttractionSiteAdmin(admin.ModelAdmin):
    list_display = ('name', 'destination', 'site_type', 'verification_status', 'is_active')
    list_filter = ('verification_status', 'is_active')
    search_fields = ('name', 'destination__name', 'site_type')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(StateProgress)
class StateProgressAdmin(admin.ModelAdmin):
    list_display = ('state', 'status', 'target_per_district', 'git_commit_hash', 'git_pushed', 'last_imported_at')
    list_filter = ('status', 'git_pushed')
    search_fields = ('state__name', 'state__code', 'git_commit_hash')


@admin.register(ImportBatch)
class ImportBatchAdmin(admin.ModelAdmin):
    list_display = ('state', 'source_file', 'created_count', 'reused_count', 'updated_count', 'skipped_bad_coords', 'status', 'created_at')
    list_filter = ('status', 'source_format', 'state')
    search_fields = ('state__name', 'source_file', 'summary_notes')


@admin.register(DistrictDiscoveryAudit)
class DistrictDiscoveryAuditAdmin(admin.ModelAdmin):
    list_display = (
        'district', 'state', 'existing_count', 'famous_missing',
        'lesser_known_missing', 'local_missing', 'new_added',
        'pending_verification_count', 'coverage_status', 'last_research_date'
    )
    list_filter = ('coverage_status', 'state')
    search_fields = ('district__name', 'state__name', 'research_sources', 'audit_notes')

