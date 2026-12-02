from django.conf import settings
from django.db import models
from django.utils import timezone

from destinations.models import Destination


class DestinationViewStat(models.Model):
    """
    Aggregated genuine page-view counter for destinations (never fabricated; starts from 0).
    Distinguished strictly from static inventory counts in analytics dashboards.
    """
    destination = models.OneToOneField(
        Destination, on_delete=models.CASCADE, related_name='view_stat'
    )
    view_count = models.PositiveIntegerField(default=0)
    last_viewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-view_count', 'destination__name']
        verbose_name = 'Destination View Statistic'
        verbose_name_plural = 'Destination View Statistics'

    def __str__(self):
        return f'{self.destination.name}: {self.view_count} views'


class AdminAuditLog(models.Model):
    """
    Security & governance audit trail for administrative actions:
    exports, data quality fixes, status changes, and user/admin updates.
    """
    class ActionType(models.TextChoices):
        DATA_QUALITY_FIX = 'DATA_QUALITY_FIX', 'Data Quality Correction'
        STATUS_CHANGE = 'STATUS_CHANGE', 'Verification Status Update'
        REPORT_EXPORT = 'REPORT_EXPORT', 'Report Generated / Exported'
        ADMIN_CONFIG = 'ADMIN_CONFIG', 'Admin Configuration Update'
        SECURITY_EVENT = 'SECURITY_EVENT', 'Security / Access Event'

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='phase7_admin_audit_logs',
    )
    action_type = models.CharField(max_length=25, choices=ActionType.choices, db_index=True)
    target_model = models.CharField(max_length=80, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    summary = models.TextField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Admin Audit Log'
        verbose_name_plural = 'Admin Audit Logs'

    def __str__(self):
        actor_name = self.actor.username if self.actor else 'System'
        return f'[{self.action_type}] {actor_name}: {self.summary[:60]}'


class SystemErrorSummary(models.Model):
    """
    Sanitized runtime warning / error summary for Admin System Health Monitoring.
    Never stores passwords, tokens, secret keys, or raw stack secrets.
    """
    component = models.CharField(max_length=80, db_index=True)
    severity = models.CharField(
        max_length=15,
        choices=[('WARNING', 'Warning'), ('ERROR', 'Error')],
        default='WARNING',
    )
    message_summary = models.CharField(max_length=255)
    occurrence_count = models.PositiveIntegerField(default=1)
    last_occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-last_occurred_at']
        verbose_name = 'System Error Summary'
        verbose_name_plural = 'System Error Summaries'

    def __str__(self):
        return f'[{self.severity}] {self.component}: {self.message_summary}'
