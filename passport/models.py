import secrets
from django.conf import settings
from django.db import models
from django.utils import timezone

from destinations.models import Destination, District, StateOrUT


def _gen_stamp_code():
    return f'IN-{secrets.token_hex(4).upper()}'


class TouristStamp(models.Model):
    """Digital Tourism Passport destination stamp earned by an authenticated tourist."""
    class VerificationMode(models.TextChoices):
        VERIFIED_GPS = 'VERIFIED_GPS', 'GPS Proximity Verified (<= 15 km)'
        TRIP_COMPLETED = 'TRIP_COMPLETED', 'Completed Trip Check-In'
        SELF_CHECKIN = 'SELF_CHECKIN', 'Manual Check-In (Unverified GPS)'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='passport_stamps')
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name='passport_stamps')
    state = models.ForeignKey(StateOrUT, on_delete=models.SET_NULL, null=True, blank=True, related_name='passport_stamps')
    district = models.ForeignKey(District, on_delete=models.SET_NULL, null=True, blank=True, related_name='passport_stamps')
    verification_mode = models.CharField(
        max_length=20, choices=VerificationMode.choices, default=VerificationMode.SELF_CHECKIN
    )
    stamp_code = models.CharField(max_length=24, unique=True, default=_gen_stamp_code)
    points_earned = models.PositiveSmallIntegerField(default=25)
    distance_from_site_km = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    visit_note = models.CharField(max_length=255, blank=True)
    stamped_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'destination')
        ordering = ['-stamped_at']
        verbose_name = 'Digital Tourism Stamp'
        verbose_name_plural = 'Digital Tourism Stamps'

    def save(self, *args, **kwargs):
        if self.destination_id:
            if not self.district_id:
                self.district_id = self.destination.district_id
            if not self.state_id:
                self.state_id = self.destination.state_id or (self.destination.district.state_id if self.destination.district_id else None)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.user.username} - {self.destination.name} ({self.stamp_code})'


class PassportBadge(models.Model):
    """All-India and Kerala tourism achievement badges."""
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255)
    icon = models.CharField(max_length=60, default='bi-award-fill')
    color_class = models.CharField(max_length=40, default='bg-warning text-dark')
    points_bonus = models.PositiveSmallIntegerField(default=50)

    class Meta:
        ordering = ['id']
        verbose_name = 'Passport Badge'
        verbose_name_plural = 'Passport Badges'

    def __str__(self):
        return self.name


class UserPassportBadge(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='earned_badges')
    badge = models.ForeignKey(PassportBadge, on_delete=models.CASCADE, related_name='awarded_users')
    earned_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ('user', 'badge')
        ordering = ['-earned_at']

    def __str__(self):
        return f'{self.user.username} -> {self.badge.name}'


class PassportProfileSetting(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='passport_setting')
    show_on_leaderboard = models.BooleanField(default=True)
    public_alias = models.CharField(max_length=80, blank=True, help_text='Optional display handle for public leaderboard')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.username} (Leaderboard={self.show_on_leaderboard})'
