from django.core.exceptions import ValidationError
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

# All-India geographic bounding envelope (covers Ladakh ~37.6N to Andaman/Indira Point ~6.5N, Gujarat ~68.0E to Arunachal ~97.6E)
INDIA_MIN_LAT, INDIA_MAX_LAT = 6.5, 37.6
INDIA_MIN_LNG, INDIA_MAX_LNG = 68.0, 97.6


def validate_india_lat_lng(latitude, longitude):
    """Validate that optional coordinates lie inside India's sovereign geographic bounding range."""
    errors = {}
    if latitude is not None:
        flat = float(latitude)
        if not (INDIA_MIN_LAT <= flat <= INDIA_MAX_LAT):
            errors['latitude'] = f'Latitude must lie within India geographic bounds ({INDIA_MIN_LAT} to {INDIA_MAX_LAT}).'
    if longitude is not None:
        flng = float(longitude)
        if not (INDIA_MIN_LNG <= flng <= INDIA_MAX_LNG):
            errors['longitude'] = f'Longitude must lie within India geographic bounds ({INDIA_MIN_LNG} to {INDIA_MAX_LNG}).'
    if errors:
        raise ValidationError(errors)


class VerificationStatus(models.TextChoices):
    LIVE = 'LIVE', 'Live (Active Authorized Provider)'
    VERIFIED = 'VERIFIED', 'Verified (Checked Against Official Source)'
    ESTIMATED = 'ESTIMATED', 'Estimated (Approximate Calculation)'
    PENDING = 'PENDING', 'Pending (Awaiting Verification)'
    EXPIRED = 'EXPIRED', 'Expired (Requires Re-verification)'


class VerifiableDataModel(models.Model):
    """
    Reusable abstract base model implementing the Global Real & Verified Data Policy.
    All important real-world records (Destinations, Attractions, Transport, Hotels, Rates)
    inherit from this model across all development phases.
    """
    source_name = models.CharField(
        max_length=200,
        verbose_name="Official Data Source Name",
        help_text="e.g. Department of Tourism, Govt of Kerala, KSRTC, DTPC, Forest Dept, KTDC"
    )
    source_url = models.URLField(
        blank=True,
        max_length=500,
        verbose_name="Data Source URL",
        help_text="Direct link to official portal or verification document"
    )
    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
        verbose_name="Verification Status"
    )
    last_verified_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Last Verified Date"
    )
    valid_until = models.DateField(
        null=True,
        blank=True,
        verbose_name="Validity Expiry Date",
        help_text="Date after which this record requires mandatory re-verification"
    )
    verified_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_%(class)s_records",
        verbose_name="Verified by Administrator"
    )
    is_demo = models.BooleanField(
        default=False,
        verbose_name="Is Demo Data",
        help_text="Must be explicitly flagged True if used for sample/testing to prevent fake data presentation"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    @property
    def is_currently_valid(self):
        """Returns True only if verified/live and not past its valid_until date."""
        if self.verification_status in [VerificationStatus.LIVE, VerificationStatus.VERIFIED]:
            if self.valid_until and self.valid_until < timezone.now().date():
                return False
            return True
        return False

    @property
    def status_badge_class(self):
        """Returns Bootstrap badge class for consistent UI rendering."""
        mapping = {
            VerificationStatus.LIVE: 'bg-success',
            VerificationStatus.VERIFIED: 'bg-primary',
            VerificationStatus.ESTIMATED: 'bg-warning text-dark',
            VerificationStatus.PENDING: 'bg-secondary',
            VerificationStatus.EXPIRED: 'bg-danger',
        }
        return mapping.get(self.verification_status, 'bg-secondary')


class PortalSettings(models.Model):
    """Admin-manageable national portal metadata, official helplines, and footer settings."""
    site_name = models.CharField(max_length=120, default='India Smart Tourism')
    site_tagline = models.CharField(max_length=180, default='Discover India, Plan Your Journey')
    official_tourism_helpline = models.CharField(max_length=40, default='1800-11-1363')
    helpline_short_code = models.CharField(max_length=20, default='1363')
    kerala_helpline = models.CharField(max_length=40, default='1800-425-4747')
    emergency_number = models.CharField(max_length=20, default='112')
    contact_email = models.EmailField(
        default='helpdesk@indiasmarttourism.example',
        help_text='Portal helpdesk placeholder or configured support email.',
    )
    contact_address = models.CharField(
        max_length=255,
        default='India Smart Tourism Portal Support Desk (Educational & Development Deployment)',
    )
    official_evisa_url = models.URLField(default='https://indianvisaonline.gov.in/')
    last_updated_display = models.DateField(default=timezone.localdate)
    disclaimer_note = models.TextField(
        default=(
            'This is an AI-powered smart tourism and intelligent travel management platform built for educational '
            'and tourism-information support. It is not an official Government of India Ministry of Tourism website. '
            'Verify visas, entry tickets, and emergency advisories with official authorities before travel.'
        )
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Portal Settings'
        verbose_name_plural = 'Portal Settings'

    def __str__(self):
        return f"{self.site_name} Settings"

    @classmethod
    def get_active(cls):
        """Return active portal settings singleton without failing on fresh/unseeded test DBs."""
        obj = cls.objects.order_by('-updated_at').first()
        if obj is None:
            obj = cls()
        return obj


class PortalAnnouncement(models.Model):
    """Announcements rendered in the accessible News & Updates ticker and Homepage Notices panel."""
    class NoticeCategory(models.TextChoices):
        ADVISORY = 'ADVISORY', 'Travel Advisory'
        WEATHER = 'WEATHER', 'Weather Bulletin'
        FESTIVAL = 'FESTIVAL', 'Festival & Cultural'
        PORTAL = 'PORTAL', 'Portal Update'
        SAMPLE = 'SAMPLE', 'Sample Notice'

    title = models.CharField(max_length=220)
    summary = models.TextField(blank=True)
    category = models.CharField(max_length=20, choices=NoticeCategory.choices, default=NoticeCategory.PORTAL)
    link_url = models.CharField(max_length=300, blank=True)
    is_sample_notice = models.BooleanField(
        default=False,
        help_text='Mark True when showing demonstration or sample notices instead of live advisories.',
    )
    show_in_ticker = models.BooleanField(default=True)
    show_in_notices_panel = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    priority_order = models.PositiveIntegerField(default=10)
    published_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['priority_order', '-published_at']

    def __str__(self):
        prefix = '[SAMPLE] ' if self.is_sample_notice else ''
        return f"{prefix}{self.title}"


class HomepageHeroSlide(models.Model):
    """Admin-manageable slides for the non-autoplaying national portal hero slideshow."""
    title = models.CharField(max_length=160)
    subtitle = models.CharField(max_length=260)
    location_label = models.CharField(max_length=120)
    badge_text = models.CharField(max_length=60, default='Featured Destination')
    image_key = models.CharField(max_length=64, blank=True)
    image_url = models.URLField(max_length=500, blank=True)
    fallback_svg = models.CharField(
        max_length=160,
        default='/static/images/fallbacks/historical-places-and-museums.svg',
    )
    cta_label = models.CharField(max_length=60, default='Explore Destinations')
    cta_url = models.CharField(max_length=300, default='/destinations/search/')
    display_order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        return f"{self.display_order}. {self.title}"


class PopularHighlightConfig(models.Model):
    """Admin-manageable popular destination showcase cards linked optionally to verified DB Destination records."""
    title = models.CharField(max_length=140)
    state_label = models.CharField(max_length=100)
    category_label = models.CharField(max_length=80)
    summary = models.CharField(max_length=240)
    destination = models.ForeignKey(
        'destinations.Destination',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='portal_highlights',
    )
    image_key = models.CharField(max_length=64, blank=True)
    image_url = models.URLField(max_length=500, blank=True)
    fallback_svg = models.CharField(
        max_length=160,
        default='/static/images/fallbacks/default-kerala.svg',
    )
    target_url = models.CharField(max_length=300, default='/destinations/search/')
    display_order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        return f"{self.display_order}. {self.title} ({self.state_label})"

    @property
    def resolved_url(self):
        if self.destination_id and self.destination:
            return self.destination.get_absolute_url()
        return self.target_url

    @property
    def resolved_image(self):
        if self.image_url:
            return self.image_url
        if self.destination_id and self.destination and self.destination.main_image_url:
            return self.destination.main_image_url
        return self.fallback_svg


class TouristInquiry(models.Model):
    """Contact form inquiry saved cleanly in PostgreSQL for portal helpdesk review."""
    name = models.CharField(max_length=120)
    email = models.EmailField()
    category = models.CharField(max_length=60, default='General Query')
    subject = models.CharField(max_length=180)
    message = models.TextField()
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.subject} ({self.email})"

