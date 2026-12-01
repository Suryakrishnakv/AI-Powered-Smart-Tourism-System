from django.contrib import admin

from transport.models import (
    DestinationTransportConnection,
    TransportDataSource,
    TransportFare,
    TransportProvider,
    TransportRoute,
    TransportRouteStop,
    TransportSchedule,
    TransportVerificationHistory,
    TripTransportSegment,
)


class TransportRouteStopInline(admin.TabularInline):
    model = TransportRouteStop
    extra = 0
    ordering = ('stop_order',)


class TransportScheduleInline(admin.TabularInline):
    model = TransportSchedule
    extra = 0


class TransportFareInline(admin.TabularInline):
    model = TransportFare
    extra = 0


@admin.register(TransportDataSource)
class TransportDataSourceAdmin(admin.ModelAdmin):
    list_display = ('name', 'authority_type', 'api_available', 'provides_live_schedules', 'is_active', 'last_checked_at')
    list_filter = ('authority_type', 'api_available', 'is_active')
    search_fields = ('name', 'coverage_notes')


@admin.register(TransportProvider)
class TransportProviderAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'provider_type', 'verification_status', 'last_verified_date')
    list_filter = ('provider_type', 'verification_status')
    search_fields = ('name', 'code')


@admin.register(TransportRoute)
class TransportRouteAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'mode', 'origin_hub', 'destination_hub', 'verification_status', 'is_active')
    list_filter = ('mode', 'verification_status', 'is_active')
    search_fields = ('code', 'name', 'origin_hub__name', 'destination_hub__name')
    inlines = [TransportRouteStopInline, TransportScheduleInline, TransportFareInline]


@admin.register(DestinationTransportConnection)
class DestinationTransportConnectionAdmin(admin.ModelAdmin):
    list_display = ('destination', 'hub', 'mode', 'requires_special_vehicle', 'verification_status', 'last_verified_date')
    list_filter = ('mode', 'requires_special_vehicle', 'verification_status')
    search_fields = ('destination__name', 'hub__name', 'last_mile_options')


@admin.register(TripTransportSegment)
class TripTransportSegmentAdmin(admin.ModelAdmin):
    list_display = ('trip', 'segment_order', 'mode', 'origin_label', 'destination_label', 'fare_amount', 'fare_basis', 'charge_scope')
    list_filter = ('mode', 'fare_basis', 'charge_scope')
    search_fields = ('trip__title', 'origin_label', 'destination_label')


@admin.register(TransportVerificationHistory)
class TransportVerificationHistoryAdmin(admin.ModelAdmin):
    list_display = ('entity_type', 'entity_label', 'old_status', 'new_status', 'changed_by', 'created_at')
    list_filter = ('entity_type', 'new_status', 'created_at')
    readonly_fields = ('entity_type', 'entity_id', 'entity_label', 'changed_by', 'old_status', 'new_status', 'change_summary', 'source_reference', 'created_at')
