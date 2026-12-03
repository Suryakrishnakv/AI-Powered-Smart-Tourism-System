from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core.models import validate_india_lat_lng
from destinations.models import Destination, District, StateOrUT


class SafetyVerificationStatus(models.TextChoices):
    VERIFIED = 'VERIFIED', 'Verified (Official Authority / Source)'
    PENDING = 'PENDING', 'Pending (Unconfirmed / Under Review)'
    EXPIRED = 'EXPIRED', 'Expired (Requires Re-verification)'
    REJECTED = 'REJECTED', 'Rejected (Excluded from Public Views)'


class WeatherForecastCache(models.Model):
    """Caches normalized Open-Meteo current, hourly, and daily weather forecasts with issue timestamps."""

    location_key = models.CharField(max_length=120, unique=True, db_index=True)
    location_name = models.CharField(max_length=200)
    district = models.ForeignKey(District, on_delete=models.SET_NULL, null=True, blank=True, related_name='weather_caches')
    destination = models.ForeignKey(Destination, on_delete=models.SET_NULL, null=True, blank=True, related_name='weather_caches')
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

    current_temp_c = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    apparent_temp_c = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    humidity_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    cloud_cover_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    wind_speed_kmh = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    wind_direction_deg = models.PositiveSmallIntegerField(null=True, blank=True)
    precipitation_mm = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    precipitation_prob_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    weather_code = models.IntegerField(null=True, blank=True)
    weather_label = models.CharField(max_length=120, blank=True)
    sunrise_str = models.CharField(max_length=40, blank=True)
    sunset_str = models.CharField(max_length=40, blank=True)

    forecast_payload = models.JSONField(default=dict, blank=True)
    source_name = models.CharField(max_length=120, default='Open-Meteo Weather API')
    source_url = models.URLField(max_length=500, default='https://open-meteo.com/')
    issued_at = models.DateTimeField(null=True, blank=True)
    fetched_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(db_index=True)
    last_error = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-fetched_at']
        verbose_name = 'Weather Forecast Cache'
        verbose_name_plural = 'Weather Forecast Caches'

    @property
    def is_expired(self):
        return self.expires_at < timezone.now()

    def __str__(self):
        return f'{self.location_name}: {self.current_temp_c}°C ({self.weather_label})'


class WeatherObservation(models.Model):
    """Historical timestamped snapshot of weather fetched from Open-Meteo for admin monitoring."""

    location_name = models.CharField(max_length=200)
    district = models.ForeignKey(District, on_delete=models.SET_NULL, null=True, blank=True)
    destination = models.ForeignKey(Destination, on_delete=models.SET_NULL, null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    temperature_c = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    apparent_temp_c = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    weather_code = models.IntegerField(null=True, blank=True)
    weather_label = models.CharField(max_length=120, blank=True)
    precipitation_mm = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    humidity_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    wind_speed_kmh = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    source_name = models.CharField(max_length=120, default='Open-Meteo Weather API')
    forecast_issued_at = models.DateTimeField(null=True, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']
        verbose_name = 'Weather Observation'
        verbose_name_plural = 'Weather Observations'

    def __str__(self):
        return f'{self.location_name} @ {self.recorded_at:%Y-%m-%d %H:%M}'


class TravelAlert(models.Model):
    """Official or staff-verified Kerala weather, disaster, coastal, forest, and closure alerts."""

    class AlertCategory(models.TextChoices):
        HEAVY_RAIN = 'HEAVY_RAIN', 'Heavy Rainfall'
        THUNDERSTORM = 'THUNDERSTORM', 'Thunderstorm'
        FLOOD = 'FLOOD', 'Flood Warning'
        LANDSLIDE = 'LANDSLIDE', 'Landslide Warning'
        STRONG_WIND = 'STRONG_WIND', 'Strong Winds'
        CYCLONE = 'CYCLONE', 'Cyclone Warning'
        COASTAL = 'COASTAL', 'Coastal / Sea Surge Warning'
        HEAT = 'HEAT', 'Heat Advisory'
        FOREST_WILDLIFE = 'FOREST_WILDLIFE', 'Forest & Wildlife Restriction'
        ROAD_CLOSURE = 'ROAD_CLOSURE', 'Road Closure / Landslip'
        DESTINATION_CLOSURE = 'DESTINATION_CLOSURE', 'Destination Closure'

    class Severity(models.TextChoices):
        ADVISORY = 'ADVISORY', 'Advisory (Yellow)'
        WATCH = 'WATCH', 'Watch (Orange)'
        WARNING = 'WARNING', 'Warning / Action Required (Red)'
        EXTREME = 'EXTREME', 'Extreme Hazard Alert'

    title = models.CharField(max_length=220)
    category = models.CharField(max_length=25, choices=AlertCategory.choices, db_index=True)
    severity = models.CharField(max_length=15, choices=Severity.choices, default=Severity.ADVISORY)
    affected_state = models.ForeignKey(
        StateOrUT, on_delete=models.SET_NULL, null=True, blank=True, related_name='travel_alerts'
    )
    affected_district = models.ForeignKey(
        District, on_delete=models.SET_NULL, null=True, blank=True, related_name='travel_alerts'
    )
    affected_destination = models.ForeignKey(
        Destination, on_delete=models.SET_NULL, null=True, blank=True, related_name='travel_alerts'
    )
    area_description = models.CharField(max_length=255, blank=True)
    description = models.TextField()
    issued_at = models.DateTimeField(default=timezone.now)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField(null=True, blank=True, db_index=True)
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(max_length=500, blank=True)
    last_checked_at = models.DateTimeField(default=timezone.now)
    verification_status = models.CharField(
        max_length=20, choices=SafetyVerificationStatus.choices, default=SafetyVerificationStatus.PENDING, db_index=True
    )
    is_live_source_feed = models.BooleanField(
        default=False,
        help_text='True only when populated from an active live warning feed; false for verified official portal checks.',
    )
    is_active = models.BooleanField(default=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_travel_alerts'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-issued_at']
        indexes = [models.Index(fields=['verification_status', 'category', 'valid_until'])]
        verbose_name = 'Kerala Travel Alert'
        verbose_name_plural = 'Kerala Travel Alerts'

    @property
    def is_valid_now(self):
        if not self.is_active or self.verification_status != SafetyVerificationStatus.VERIFIED:
            return False
        if self.valid_until and self.valid_until < timezone.now():
            return False
        return True

    def __str__(self):
        return f'[{self.get_severity_display()}] {self.title}'


class FestivalEvent(models.Model):
    """Verified Kerala cultural, temple, church, mosque, boat race, and tourism festival calendar."""

    class EventCategory(models.TextChoices):
        TEMPLE = 'TEMPLE', 'Temple Festival'
        CHURCH = 'CHURCH', 'Church Feast / Festival'
        MOSQUE = 'MOSQUE', 'Mosque Uroos / Festival'
        BOAT_RACE = 'BOAT_RACE', 'Vallam Kali / Boat Race'
        HARVEST_CULTURAL = 'HARVEST_CULTURAL', 'Harvest / Cultural & Heritage Event'
        THEYYAM_RITUAL = 'THEYYAM_RITUAL', 'Theyyam / Traditional Ritual Art'
        PILGRIMAGE = 'PILGRIMAGE', 'Pilgrimage Season'
        DISTRICT_TOURISM = 'DISTRICT_TOURISM', 'District Tourism Festival'

    name = models.CharField(max_length=220)
    slug = models.SlugField(max_length=240, unique=True)
    state = models.ForeignKey(
        StateOrUT, on_delete=models.PROTECT, null=True, blank=True, related_name='festivals'
    )
    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name='festivals')
    location_name = models.CharField(max_length=200)
    nearby_destination = models.ForeignKey(
        Destination, on_delete=models.SET_NULL, null=True, blank=True, related_name='nearby_festivals'
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    category = models.CharField(max_length=25, choices=EventCategory.choices, db_index=True)
    cultural_type = models.CharField(max_length=120, blank=True)
    description = models.TextField()

    malayalam_calendar_note = models.CharField(
        max_length=200, blank=True,
        help_text='Traditional Malayalam / lunar season note (dates vary each Gregorian year).',
    )
    start_date = models.DateField(null=True, blank=True, db_index=True)
    end_date = models.DateField(null=True, blank=True)
    active_months = models.JSONField(default=list, blank=True, help_text='List of typical month integers (1-12)')
    schedule_summary = models.CharField(max_length=255, blank=True)
    dates_confirmed = models.BooleanField(
        default=False,
        help_text='Check True only when exact Gregorian start/end dates are officially confirmed by organizer.',
    )

    organizing_authority = models.CharField(max_length=200)
    source_name = models.CharField(max_length=200)
    official_url = models.URLField(max_length=500, blank=True)
    image_url = models.URLField(max_length=500, blank=True)
    image_attribution = models.CharField(max_length=200, blank=True)

    verification_status = models.CharField(
        max_length=20, choices=SafetyVerificationStatus.choices, default=SafetyVerificationStatus.PENDING, db_index=True
    )
    last_verified_date = models.DateField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_festivals'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_date', 'district__name', 'name']
        unique_together = ('name', 'district')
        verbose_name = 'Kerala Festival / Event'
        verbose_name_plural = 'Kerala Festivals & Events'

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot precede start date.'})
        validate_india_lat_lng(self.latitude, self.longitude)

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None and self.district_id and not self.state_id:
            self.state_id = self.district.state_id
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('safety:festival_detail', kwargs={'slug': self.slug})

    @property
    def date_display(self):
        if self.dates_confirmed and self.start_date:
            if self.end_date and self.end_date != self.start_date:
                return f'{self.start_date:%d %b %Y} – {self.end_date:%d %b %Y}'
            return f'{self.start_date:%d %b %Y}'
        if self.malayalam_calendar_note:
            return f'Seasonal ({self.malayalam_calendar_note}) — Upcoming dates PENDING confirmation'
        return 'Dates PENDING official organizer announcement'

    def __str__(self):
        return f'{self.name} ({self.district.name})'


class EmergencyService(models.Model):
    """Verified Kerala emergency services directory & interactive map emergency layers."""

    class ServiceCategory(models.TextChoices):
        POLICE = 'POLICE', 'Police Station / Emergency (112 / 100)'
        AMBULANCE = 'AMBULANCE', 'Ambulance Service (108 / Kaniv)'
        FIRE_RESCUE = 'FIRE_RESCUE', 'Fire & Rescue Services (101)'
        HOSPITAL = 'HOSPITAL', 'Hospital / Trauma Care'
        GOVT_EMERGENCY = 'GOVT_EMERGENCY', 'Government Emergency Helpline'
        DISTRICT_CONTROL = 'DISTRICT_CONTROL', 'District Emergency Control Room (1077)'
        FOREST_WILDLIFE = 'FOREST_WILDLIFE', 'Forest & Wildlife Assistance'
        COASTAL_MARINE = 'COASTAL_MARINE', 'Coastal & Marine Police / Lifeguard'
        TOURIST_ASSISTANCE = 'TOURIST_ASSISTANCE', 'Kerala Tourist Assistance / Police'

    organization_name = models.CharField(max_length=220)
    category = models.CharField(max_length=25, choices=ServiceCategory.choices, db_index=True)
    state = models.ForeignKey(
        StateOrUT, on_delete=models.SET_NULL, null=True, blank=True, related_name='emergency_services'
    )
    district = models.ForeignKey(
        District, on_delete=models.SET_NULL, null=True, blank=True, related_name='emergency_services'
    )
    locality = models.CharField(max_length=150, blank=True)
    address = models.TextField(blank=True)
    phone_number = models.CharField(max_length=80)
    alternate_phone = models.CharField(max_length=80, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_statewide_helpline = models.BooleanField(default=False)
    notes = models.CharField(max_length=255, blank=True)

    source_name = models.CharField(max_length=200)
    source_url = models.URLField(max_length=500, blank=True)
    last_verified_date = models.DateField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=20, choices=SafetyVerificationStatus.choices, default=SafetyVerificationStatus.PENDING, db_index=True
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_emergency_services'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_statewide_helpline', 'district__name', 'category', 'organization_name']
        verbose_name = 'Kerala Emergency Service'
        verbose_name_plural = 'Kerala Emergency Services'

    def clean(self):
        super().clean()
        validate_india_lat_lng(self.latitude, self.longitude)

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None and self.district_id and not self.state_id:
            self.state_id = self.district.state_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.organization_name} ({self.phone_number})'


class EmergencyContact(models.Model):
    """Private personal emergency contact stored by an authenticated tourist for SOS preparation."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='personal_emergency_contacts')
    contact_name = models.CharField(max_length=120)
    relationship = models.CharField(max_length=60, blank=True)
    phone_number = models.CharField(max_length=30)
    email = models.EmailField(blank=True)
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_primary', 'contact_name']
        verbose_name = 'Tourist Personal Emergency Contact'
        verbose_name_plural = 'Tourist Personal Emergency Contacts'

    def __str__(self):
        return f'{self.contact_name} ({self.user.username})'


class SOSAlert(models.Model):
    """User-confirmed SOS event log; never submits or claims dispatch without explicit user confirmation."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sos_alerts'
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_source = models.CharField(
        max_length=15, choices=[('GPS', 'Browser GPS'), ('MANUAL', 'Manual Location')], default='MANUAL'
    )
    location_label = models.CharField(max_length=255, blank=True)
    location_link = models.URLField(max_length=500, blank=True)
    gps_consent_granted = models.BooleanField(default=False)
    recipient_label = models.CharField(max_length=200)
    recipient_phone = models.CharField(max_length=80, blank=True)
    emergency_message = models.TextField()
    user_confirmed = models.BooleanField(default=True)
    external_dispatch_claimed = models.BooleanField(
        default=False,
        help_text='Always False unless an authorized real PSAP dispatch integration returns confirmation.',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Tourist SOS Event Log'
        verbose_name_plural = 'Tourist SOS Event Logs'

    def __str__(self):
        return f'SOS ({self.user.username} @ {self.created_at:%Y-%m-%d %H:%M})'


class DestinationSafetyNotice(models.Model):
    """Verified terrain-specific & destination safety instructions, seasonal restrictions, and guide rules."""

    class TerrainType(models.TextChoices):
        HILL_STATION = 'HILL_STATION', 'Hill Station & Viewpoint'
        WATERFALL = 'WATERFALL', 'Waterfall & Slippery Rocks'
        BEACH = 'BEACH', 'Beach & Coastal Rip Currents'
        FOREST_WILDLIFE = 'FOREST_WILDLIFE', 'Forest & Wildlife Sanctuary'
        BACKWATER = 'BACKWATER', 'Backwaters & Boating'
        TREKKING = 'TREKKING', 'Trekking Route'
        ADVENTURE = 'ADVENTURE', 'Adventure Tourism Site'
        REMOTE = 'REMOTE', 'Remote / Limited Network Area'

    destination = models.ForeignKey(
        Destination, on_delete=models.CASCADE, null=True, blank=True, related_name='safety_notices'
    )
    terrain_type = models.CharField(max_length=25, choices=TerrainType.choices, db_index=True)
    title = models.CharField(max_length=220)
    safety_instructions = models.TextField()
    restricted_area_note = models.CharField(max_length=255, blank=True)
    seasonal_restriction_note = models.CharField(max_length=255, blank=True)
    requires_authorized_guide = models.BooleanField(default=False)
    authority_name = models.CharField(max_length=200)
    authority_contact = models.CharField(max_length=120, blank=True)
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(max_length=500, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=20, choices=SafetyVerificationStatus.choices, default=SafetyVerificationStatus.PENDING, db_index=True
    )
    last_verified_date = models.DateField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_safety_notices'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['terrain_type', '-last_verified_date']
        verbose_name = 'Destination Safety Notice'
        verbose_name_plural = 'Destination Safety Notices'

    @property
    def is_currently_valid(self):
        if self.verification_status != SafetyVerificationStatus.VERIFIED:
            return False
        if self.valid_until and self.valid_until < timezone.now().date():
            return False
        return True

    def __str__(self):
        return f'{self.title} ({self.get_terrain_type_display()})'


class TouristNotificationPreference(models.Model):
    """Configurable per-user notification toggles; push disabled unless real service configured."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notification_preference'
    )
    notify_weather_warnings = models.BooleanField(default=True)
    notify_travel_advisories = models.BooleanField(default=True)
    notify_festivals = models.BooleanField(default=True)
    notify_closures = models.BooleanField(default=True)
    notify_trip_safety = models.BooleanField(default=True)
    in_app_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=False)
    push_enabled = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tourist Notification Preference'
        verbose_name_plural = 'Tourist Notification Preferences'

    def __str__(self):
        return f'Notification Prefs ({self.user.username})'


class TourismNotification(models.Model):
    """Deduplicated in-app smart tourism notification."""

    class Category(models.TextChoices):
        WEATHER_WARNING = 'WEATHER_WARNING', 'Weather Warning'
        TRAVEL_ADVISORY = 'TRAVEL_ADVISORY', 'Official Travel Advisory'
        FESTIVAL = 'FESTIVAL', 'Upcoming Kerala Festival'
        CLOSURE = 'CLOSURE', 'Destination / Road Closure'
        SCHEDULE_CHANGE = 'SCHEDULE_CHANGE', 'Verified Schedule Change'
        TRIP_SAFETY = 'TRIP_SAFETY', 'Trip Safety Update'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tourism_notifications')
    category = models.CharField(max_length=25, choices=Category.choices, db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    action_url = models.CharField(max_length=300, blank=True)
    dedup_key = models.CharField(max_length=160, blank=True, db_index=True)
    is_read = models.BooleanField(default=False, db_index=True)
    email_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'dedup_key'],
                condition=~models.Q(dedup_key=''),
                name='unique_user_notification_dedup_key',
            )
        ]
        verbose_name = 'Tourism Notification'
        verbose_name_plural = 'Tourism Notifications'

    def __str__(self):
        return f'[{self.category}] {self.user.username}: {self.title}'


class SafetyVerificationHistory(models.Model):
    """Immutable audit log for admin updates to Alerts, Festivals, Emergency Services & Safety Notices."""

    entity_type = models.CharField(max_length=40, db_index=True)
    entity_id = models.PositiveIntegerField()
    entity_label = models.CharField(max_length=220)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    old_status = models.CharField(max_length=30, blank=True)
    new_status = models.CharField(max_length=30, blank=True)
    change_summary = models.TextField()
    source_reference = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['entity_type', 'entity_id', '-created_at'])]
        verbose_name = 'Safety Verification Audit Entry'
        verbose_name_plural = 'Safety Verification Audit Entries'

    def __str__(self):
        return f'[{self.entity_type} #{self.entity_id}] {self.entity_label} ({self.new_status})'
