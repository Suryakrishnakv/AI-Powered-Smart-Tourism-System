from django.contrib import admin

from .models import AdminAuditLog, DestinationViewStat, SystemErrorSummary


@admin.register(DestinationViewStat)
class DestinationViewStatAdmin(admin.ModelAdmin):
    list_display = ('destination', 'view_count', 'last_viewed_at')
    search_fields = ('destination__name', 'destination__district__name')
    readonly_fields = ('destination', 'view_count', 'last_viewed_at')


@admin.register(AdminAuditLog)
class AdminAuditLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'actor', 'action_type', 'target_model', 'target_id', 'ip_address')
    list_filter = ('action_type', 'target_model')
    search_fields = ('summary', 'actor__username', 'target_model')
    readonly_fields = ('actor', 'action_type', 'target_model', 'target_id', 'summary', 'ip_address', 'created_at')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SystemErrorSummary)
class SystemErrorSummaryAdmin(admin.ModelAdmin):
    list_display = ('component', 'severity', 'message_summary', 'occurrence_count', 'last_occurred_at')
    list_filter = ('severity', 'component')
    search_fields = ('component', 'message_summary')
