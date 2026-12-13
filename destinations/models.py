import secrets
from datetime import timedelta
from django.db import models
from django.db.models import Q, F
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.urls import reverse
from django.utils import timezone
from core.models import VerifiableDataModel, validate_india_lat_lng


class Country(VerifiableDataModel):
    """Sovereign country level of the national tourism hierarchy (India)."""
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    iso_code = models.CharField(max_length=5, unique=True, default='IN')
    iso3_code = models.CharField(max_length=5, default='IND')
    capital = models.CharField(max_length=120, default='New Delhi')

    class Meta:
        ordering = ['name']
        verbose_name = 'Country'
        verbose_name_plural = 'Countries'

    def __str__(self):
        return f'{self.name} ({self.iso_code})'


class StateOrUT(VerifiableDataModel):
    """All 28 Indian States and 8 Union Territories under Country."""
    class RegionType(models.TextChoices):
        STATE = 'STATE', 'State'
        UT = 'UT', 'Union Territory'

    country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name='states')
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    code = models.CharField(max_length=10, unique=True, help_text='Official state/UT code (e.g. KL, TN, KA, DL, JK)')
    region_type = models.CharField(max_length=10, choices=RegionType.choices, default=RegionType.STATE, db_index=True)
    capital = models.CharField(max_length=120, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    official_tourism_website = models.URLField(max_length=500, blank=True)
    tourism_helpline = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    cover_image_url = models.URLField(max_length=500, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'State / Union Territory'
        verbose_name_plural = 'States & Union Territories'

    def __str__(self):
        return f'{self.name} ({self.get_region_type_display()})'

    def get_absolute_url(self):
        return reverse('destinations:state_detail', kwargs={'state_slug': self.slug})


class District(VerifiableDataModel):
    """
    Administrative district belonging to an Indian State or Union Territory.
    Preserves all 14 existing Kerala district records, slugs, and IDs cleanly.
    """
    state = models.ForeignKey(
        StateOrUT, on_delete=models.PROTECT, related_name='districts',
        null=True, blank=True, verbose_name='State / Union Territory'
    )
    name = models.CharField(max_length=100, verbose_name="District Name")
    slug = models.SlugField(max_length=120, unique=True)
    district_code = models.CharField(max_length=20, blank=True, verbose_name="Official District Code")
    lgd_code = models.CharField(max_length=20, blank=True, verbose_name="LGD Code")
    former_names = models.CharField(
        max_length=255,
        blank=True,
        help_text="Alternative or former official spellings for search matching",
    )
    headquarters = models.CharField(max_length=100, blank=True, verbose_name="District Headquarters")
    description = models.TextField(blank=True, verbose_name="District Overview")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, verbose_name="Center Latitude")
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, verbose_name="Center Longitude")
    cover_image = models.ImageField(upload_to='districts/', blank=True, null=True)
    cover_image_url = models.URLField(max_length=500, blank=True, help_text="Verified official or Commons image URL")
    official_dtpc_website = models.URLField(max_length=500, blank=True, verbose_name="Official DTPC / District Portal")
    dtpc_contact = models.CharField(max_length=200, blank=True, verbose_name="District Helpline / Contact")
    is_active = models.BooleanField(default=True, db_index=True)
    requires_additional_research = models.BooleanField(
        default=False,
        help_text="True when verified attractions in PostgreSQL remain below target coverage threshold",
    )
    research_notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['name']
        unique_together = ('state', 'name')
        verbose_name = "District"
        verbose_name_plural = "Districts"

    def __str__(self):
        return f'{self.name} ({self.state.code})' if self.state_id else self.name

    def clean(self):
        super().clean()
        if self.latitude is not None and (self.latitude < -90 or self.latitude > 90):
            raise ValidationError({'latitude': 'Latitude must be between -90 and 90 degrees.'})
        if self.longitude is not None and (self.longitude < -180 or self.longitude > 180):
            raise ValidationError({'longitude': 'Longitude must be between -180 and 180 degrees.'})


class City(VerifiableDataModel):
    """Major city / town / gateway urban centre linked to an Indian State/UT and District."""
    state = models.ForeignKey(StateOrUT, on_delete=models.PROTECT, related_name='cities')
    district = models.ForeignKey(District, on_delete=models.SET_NULL, null=True, blank=True, related_name='cities')
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    is_major_hub = models.BooleanField(default=True)
    locality_type = models.CharField(
        max_length=20,
        choices=[('CITY', 'City'), ('TOWN', 'Town'), ('VILLAGE', 'Village')],
        default='CITY',
    )
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['state__name', 'name']
        unique_together = ('state', 'name')
        verbose_name = 'City / Town'
        verbose_name_plural = 'Cities & Towns'

    def clean(self):
        super().clean()
        validate_india_lat_lng(self.latitude, self.longitude)

    def __str__(self):
        return f'{self.name}, {self.state.code}'


class TourismRegion(VerifiableDataModel):
    """Sub-state or multi-district tourism circuit/zone (e.g. Munnar High Range, Malabar Coast, Golden Triangle)."""
    state = models.ForeignKey(StateOrUT, on_delete=models.PROTECT, related_name='tourism_regions')
    district = models.ForeignKey(District, on_delete=models.SET_NULL, null=True, blank=True, related_name='tourism_regions')
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['state__name', 'name']
        unique_together = ('state', 'name')
        verbose_name = 'Tourism Region'
        verbose_name_plural = 'Tourism Regions'

    def __str__(self):
        return f'{self.name} ({self.state.code})'


class Category(models.Model):
    """
    Categories of tourist destinations (Hill Stations, Beaches, Waterfalls, Temples, etc.).
    """
    name = models.CharField(max_length=100, unique=True, verbose_name="Category Name")
    slug = models.SlugField(max_length=100, unique=True)
    icon = models.CharField(max_length=50, default='bi-geo-alt', help_text="Bootstrap Icons class (e.g. bi-water)")
    description = models.TextField(blank=True, verbose_name="Description")

    class Meta:
        ordering = ['name']
        verbose_name = "Destination Category"
        verbose_name_plural = "Destination Categories"

    def __str__(self):
        return self.name


class Destination(VerifiableDataModel):
    """
    Real tourist destination belonging strictly to an Indian State/UT and District.
    Inherits VerifiableDataModel for strict source provenance & verification status.
    """
    class AttractionType(models.TextChoices):
        MAJOR = 'MAJOR', 'Major Attraction'
        POPULAR = 'POPULAR', 'Popular Attraction'
        LESSER_KNOWN = 'LESSER_KNOWN', 'Lesser-Known Place'
        LOCAL = 'LOCAL', 'Local Sightseeing'
        HIDDEN_GEM = 'HIDDEN_GEM', 'Hidden Gem'

    name = models.CharField(max_length=200, verbose_name="Destination Name")
    alternative_name = models.CharField(max_length=200, blank=True, verbose_name="Alternative / Local Name")
    local_language_name = models.CharField(max_length=200, blank=True, verbose_name="Local Language Name")
    slug = models.SlugField(max_length=200, unique=True)
    country = models.ForeignKey(Country, on_delete=models.PROTECT, null=True, blank=True, related_name='destinations')
    state = models.ForeignKey(StateOrUT, on_delete=models.PROTECT, null=True, blank=True, related_name='destinations')
    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name='destinations', verbose_name="District")
    city = models.ForeignKey(City, on_delete=models.SET_NULL, null=True, blank=True, related_name='destinations')
    tourism_region = models.ForeignKey(
        TourismRegion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='destinations',
    )
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='destinations', verbose_name="Category")
    subcategory = models.CharField(max_length=120, blank=True, verbose_name="Subcategory")
    attraction_type = models.CharField(
        max_length=24,
        choices=AttractionType.choices,
        default=AttractionType.POPULAR,
        db_index=True,
        verbose_name="Attraction Tier",
    )

    short_description = models.TextField(max_length=500, verbose_name="Brief Summary")
    detailed_description = models.TextField(verbose_name="Detailed Description")
    tourist_significance = models.TextField(blank=True, verbose_name="Tourist & Cultural Significance")
    research_source_urls = models.TextField(
        blank=True,
        verbose_name="Research & Reference Source URLs",
        help_text="Newline or comma-separated multi-source verification URLs",
    )
    village_locality = models.CharField(max_length=150, blank=True, verbose_name="Village / Locality / Taluk")
    full_address = models.TextField(blank=True, verbose_name="Full Official Address")
    
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, verbose_name="GPS Latitude")
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, verbose_name="GPS Longitude")
    
    main_image = models.ImageField(upload_to='destinations/', blank=True, null=True, verbose_name="Uploaded Cover Image")
    main_image_url = models.URLField(max_length=500, blank=True, help_text="Verified high-res URL (Kerala Tourism / Wikimedia Commons)")
    image_caption = models.CharField(max_length=255, blank=True, verbose_name="Image Caption")
    image_attribution = models.CharField(max_length=255, blank=True, verbose_name="License & Photographer Credit")

    available_activities = models.TextField(blank=True, help_text="Comma-separated activities (e.g. Boating, Swimming, Trekking, Photography)")
    entry_fee = models.CharField(max_length=150, blank=True, help_text="Official entry ticket fee structure or 'Free / No Entry Fee'")
    opening_hours = models.CharField(max_length=150, blank=True, help_text="Official visiting hours (e.g. 9:00 AM - 5:00 PM)")
    best_time_to_visit = models.CharField(max_length=100, blank=True, default="October to March")
    nearest_railway_station = models.CharField(max_length=150, blank=True)
    nearest_airport = models.CharField(max_length=150, blank=True)
    how_to_reach = models.TextField(blank=True)
    nearby_places_text = models.TextField(blank=True)
    contact_info = models.CharField(max_length=200, blank=True, verbose_name="Official Contact / Help Desk")
    official_website = models.URLField(max_length=500, blank=True, verbose_name="Official Webpage")
    official_email = models.EmailField(blank=True, verbose_name="Official Contact Email")
    
    # Detailed Visitor Information
    weekly_closing_day = models.CharField(max_length=100, blank=True, verbose_name="Weekly Closing Day(s)", help_text="e.g. Closed on Mondays or Open all 7 days")
    expected_visit_duration = models.CharField(max_length=100, blank=True, verbose_name="Expected Visit Duration", help_text="e.g. 1-2 hours, Half day, Full day")
    visitor_guidelines = models.TextField(blank=True, verbose_name="Visitor Guidelines", help_text="Dress code, cultural decorum, photography permissions")
    safety_instructions = models.TextField(blank=True, verbose_name="Safety & Caution Instructions", help_text="Tide warnings, steep terrain, slippery trails, monsoon guidelines")
    permit_requirements = models.TextField(blank=True, verbose_name="Permit, Booking & Access Restrictions", help_text="Forest department permits, Hydel passes, advance online slots, seasonal closures")
    accessibility_info = models.CharField(max_length=255, blank=True, verbose_name="Accessibility Information", help_text="Wheelchair access, ramps, elevator status")
    coordinate_source = models.CharField(max_length=150, blank=True, default="Kerala Tourism / OSM Survey", verbose_name="GPS Coordinate Source")
    coordinate_precision = models.CharField(
        max_length=30,
        choices=[
            ('EXACT_ENTRANCE', 'Exact Entrance / Visitor Gate'),
            ('VIEWPOINT', 'Landmark / Viewpoint Pin'),
            ('ESTIMATED_LOCALITY', 'Estimated Locality Center'),
            ('BOUNDARY_SLIVER', 'Verified Coastal / Forest Boundary Edge'),
        ],
        default='EXACT_ENTRANCE',
        verbose_name="Coordinate Precision"
    )
    
    is_featured = models.BooleanField(default=False, verbose_name="Featured Destination")

    class Meta:
        ordering = ['name']
        verbose_name = "Tourist Destination"
        verbose_name_plural = "Tourist Destinations"
        unique_together = ('name', 'district')
        indexes = [
            models.Index(fields=['district', 'verification_status']),
            models.Index(fields=['category', 'verification_status']),
        ]

    def __str__(self):
        return f"{self.name} ({self.district.name})"

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None and self.district_id:
            dist = self.district
            if dist.state_id:
                if not self.state_id:
                    self.state_id = dist.state_id
                if not self.country_id:
                    self.country_id = dist.state.country_id
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.latitude is not None and (self.latitude < -90 or self.latitude > 90):
            raise ValidationError({'latitude': 'Latitude must be between -90 and 90 degrees.'})
        if self.longitude is not None and (self.longitude < -180 or self.longitude > 180):
            raise ValidationError({'longitude': 'Longitude must be between -180 and 180 degrees.'})

    def get_absolute_url(self):
        return reverse('destinations:destination_detail', kwargs={'district_slug': self.district.slug, 'slug': self.slug})

    @property
    def fallback_image_url(self):
        """Returns a category-matched local SVG fallback asset (never an unrelated photo)."""
        valid_categories = {
            'beaches-and-coastal',
            'hill-stations-and-nature',
            'waterfalls',
            'wildlife-and-ecotourism',
            'dams-lakes-and-backwaters',
            'temples-and-religious',
            'historical-places-and-museums',
            'parks-culture-and-entertainment',
        }
        cat_slug = self.category.slug if self.category_id and self.category else 'default-kerala'
        fname = cat_slug if cat_slug in valid_categories else 'default-kerala'
        return f'/static/images/fallbacks/{fname}.svg'

    @property
    def display_image_url(self):
        """Returns primary uploaded/URL image cleanly without extra N+1 gallery queries on listing pages."""
        if self.main_image:
            return self.main_image.url
        cache = getattr(self, '_prefetched_objects_cache', {})
        if 'gallery_images' in cache:
            for g in cache['gallery_images']:
                if g.is_primary and g.display_image_url:
                    return g.display_image_url
        if self.main_image_url:
            return self.main_image_url
        return self.fallback_image_url

    @property
    def activities_list(self):
        """Returns list of activities parsed from comma-separated string."""
        if not self.available_activities:
            return []
        return [act.strip() for act in self.available_activities.split(',') if act.strip()]

    @property
    def average_rating(self):
        avg = self.reviews.filter(is_approved=True).aggregate(models.Avg('rating'))['rating__avg']
        return round(avg, 1) if avg else None

    @property
    def approved_reviews_count(self):
        return self.reviews.filter(is_approved=True).count()


class DestinationReview(models.Model):
    """
    Tourist ratings and verified reviews for a Kerala destination.
    """
    destination = models.ForeignKey(
        Destination,
        on_delete=models.CASCADE,
        related_name='reviews',
        verbose_name="Destination"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='destination_reviews',
        verbose_name="Tourist"
    )
    rating = models.PositiveSmallIntegerField(
        choices=[(1, '1 Star'), (2, '2 Stars'), (3, '3 Stars'), (4, '4 Stars'), (5, '5 Stars')],
        default=5,
        verbose_name="Rating (1-5)"
    )
    title = models.CharField(max_length=150, blank=True, verbose_name="Review Title")
    comment = models.TextField(verbose_name="Review Feedback")
    visit_date = models.DateField(blank=True, null=True, verbose_name="Date of Visit")
    is_approved = models.BooleanField(default=True, verbose_name="Approved for Display")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Destination Review & Rating"
        verbose_name_plural = "Destination Reviews & Ratings"

    def __str__(self):
        return f"{self.user.username} - {self.destination.name} ({self.rating}★)"


def validate_image_file_size(file_obj):
    """Enforce <= 5 MB maximum upload size for destination gallery uploads."""
    if file_obj and getattr(file_obj, 'size', 0) > 5 * 1024 * 1024:
        raise ValidationError('Uploaded image file size must not exceed 5 MB.')


class DestinationImage(models.Model):
    """
    Multiple verified gallery images for a single destination with primary thumbnail,
    ordering, alt text, source provenance, and Creative Commons attribution tracking.
    """
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name='gallery_images')
    image = models.ImageField(
        upload_to='destinations/gallery/',
        blank=True,
        null=True,
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp', 'gif', 'avif']),
            validate_image_file_size,
        ],
    )
    image_url = models.URLField(max_length=500, blank=True, help_text="Verified Wikimedia Commons or official tourism image URL")
    title = models.CharField(max_length=200, blank=True, verbose_name="Image Title")
    caption = models.CharField(max_length=255, blank=True)
    alt_text = models.CharField(max_length=255, blank=True, verbose_name="Accessible Alt Text")
    source_name = models.CharField(max_length=200, blank=True, default="Wikimedia Commons")
    source_url = models.URLField(max_length=500, blank=True)
    license_info = models.CharField(max_length=150, blank=True, default="Creative Commons Attribution-Share Alike")
    photographer_attribution = models.CharField(max_length=200, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0, db_index=True, verbose_name="Display Order")
    is_primary = models.BooleanField(default=False, db_index=True, verbose_name="Primary Thumbnail")
    is_verified = models.BooleanField(default=False, db_index=True, verbose_name="Verified Relevance")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_primary', 'display_order', 'id']
        verbose_name = "Destination Gallery Image"
        verbose_name_plural = "Destination Gallery Images"
        indexes = [
            models.Index(fields=['destination', 'is_primary']),
            models.Index(fields=['destination', 'display_order']),
        ]

    def __str__(self):
        return f"{self.title or 'Gallery image'} for {self.destination.name}"

    def clean(self):
        super().clean()
        if not self.image and not (self.image_url or '').strip():
            raise ValidationError('Provide either an uploaded image file or a verified image URL.')
        if self.image_url:
            clean_url = self.image_url.strip()
            dup_qs = DestinationImage.objects.filter(destination_id=self.destination_id, image_url=clean_url)
            if self.pk:
                dup_qs = dup_qs.exclude(pk=self.pk)
            if dup_qs.exists():
                raise ValidationError({'image_url': 'This image URL is already attached to this destination.'})

    def save(self, *args, **kwargs):
        if self.destination_id and not self.alt_text:
            self.alt_text = (self.caption or self.title or f"{self.destination.name} view")[:255]
        if self.destination_id and not self.title:
            self.title = (self.caption or self.destination.name)[:200]
        super().save(*args, **kwargs)
        if self.is_primary and self.destination_id:
            DestinationImage.objects.filter(
                destination_id=self.destination_id, is_primary=True
            ).exclude(pk=self.pk).update(is_primary=False)
            # Keep parent Destination primary thumbnail aligned cleanly for fast card rendering
            if self.image and self.destination.main_image != self.image:
                Destination.objects.filter(pk=self.destination_id).update(main_image=self.image.name)
            elif self.image_url and self.destination.main_image_url != self.image_url:
                Destination.objects.filter(pk=self.destination_id).update(main_image_url=self.image_url)

    @property
    def display_image_url(self):
        if self.image:
            return self.image.url
        return self.image_url


def generate_share_token():
    """Return a URL-safe cryptographic sharing token."""
    return secrets.token_urlsafe(32)


class SavedTrip(models.Model):
    """
    Tourist-saved multi-day Kerala trip itinerary with budgeting, optimization, and sharing support.
    """
    class TripStatus(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        UPCOMING = 'UPCOMING', 'Upcoming'
        COMPLETED = 'COMPLETED', 'Completed'

    class TravelMode(models.TextChoices):
        DRIVING = 'driving', 'Car / Cab (Driving)'
        WALKING = 'walking', 'Walking'
        CYCLING = 'cycling', 'Cycling'
        TRANSIT = 'transit', 'Public Transit'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='saved_trips',
        verbose_name="Tourist User"
    )
    title = models.CharField(max_length=200, default="My Kerala Trip", verbose_name="Trip Title")
    notes = models.TextField(blank=True, verbose_name="Trip Notes")
    starting_location_name = models.CharField(max_length=200, blank=True, default="Kochi (Ernakulam)", verbose_name="Starting Location")
    starting_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    starting_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    starting_transport_hub = models.ForeignKey(
        'TransportHub',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='starting_trips',
        verbose_name="Starting Transport Hub"
    )
    destination_region = models.ForeignKey(
        District,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='targeted_trips',
        verbose_name="Primary Target District"
    )
    start_date = models.DateField(null=True, blank=True, verbose_name="Start Date")
    end_date = models.DateField(null=True, blank=True, verbose_name="End Date")
    number_of_travellers = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name="Number of Travellers"
    )
    total_budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        verbose_name="Total Trip Budget (INR)"
    )
    travel_preferences = models.CharField(
        max_length=255,
        blank=True,
        help_text="Comma-separated travel preferences (e.g. Nature, Photography, Heritage)",
        verbose_name="Travel Preferences"
    )
    travel_mode = models.CharField(
        max_length=20,
        choices=TravelMode.choices,
        default=TravelMode.DRIVING,
        verbose_name="Preferred Travel Mode"
    )
    trip_status = models.CharField(
        max_length=20,
        choices=TripStatus.choices,
        default=TripStatus.DRAFT,
        verbose_name="Trip Lifecycle Status"
    )
    include_unverified = models.BooleanField(
        default=False,
        verbose_name="Include Unverified Destinations (With Warning)"
    )
    optimization_applied = models.BooleanField(default=False, verbose_name="Route Sequence Optimized")
    original_distance_km = models.DecimalField(max_digits=8, decimal_places=2, default=0.0)
    total_distance_km = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=0.0,
        verbose_name="Total Route Distance (km)"
    )
    estimated_duration_min = models.IntegerField(
        default=0,
        verbose_name="Estimated Duration (Minutes)"
    )
    estimated_transport_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)
    estimated_entry_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)
    estimated_permit_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)
    estimated_accommodation_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)
    estimated_other_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)
    is_public = models.BooleanField(default=False, verbose_name="Shared Publicly")
    client_sync_id = models.CharField(
        max_length=80, blank=True, db_index=True,
        help_text="Client-generated offline sync ID for idempotent synchronization without duplicates."
    )
    sync_version = models.PositiveIntegerField(
        default=1,
        help_text="Server revision counter used to detect and protect against stale offline overwrites."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Saved Trip Itinerary"
        verbose_name_plural = "Saved Trip Itineraries"
        indexes = [
            models.Index(fields=['user', 'trip_status', '-created_at']),
            models.Index(fields=['user', '-updated_at']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__isnull=True) | Q(start_date__isnull=True) | Q(end_date__gte=F('start_date')),
                name='savedtrip_end_date_gte_start_date',
            ),
            models.CheckConstraint(
                condition=Q(number_of_travellers__gte=1),
                name='savedtrip_positive_travellers',
            ),
            models.CheckConstraint(
                condition=Q(total_budget__isnull=True) | Q(total_budget__gte=0),
                name='savedtrip_non_negative_budget',
            ),
            models.UniqueConstraint(
                fields=['user', 'client_sync_id'],
                condition=Q(client_sync_id__gt=''),
                name='savedtrip_unique_client_sync_per_user',
            ),
        ]

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot be earlier than start date.'})
        if self.number_of_travellers is not None and self.number_of_travellers < 1:
            raise ValidationError({'number_of_travellers': 'Number of travellers must be at least 1.'})
        if self.total_budget is not None and self.total_budget < 0:
            raise ValidationError({'total_budget': 'Total budget cannot be negative.'})

    @property
    def duration_days(self):
        """Return number of days covered by start_date..end_date, defaulting to max stop day or 1."""
        if self.start_date and self.end_date:
            return max(1, (self.end_date - self.start_date).days + 1)
        day_count = self.days.count()
        return max(1, day_count)

    @property
    def preferences_list(self):
        if not self.travel_preferences:
            return []
        return [p.strip() for p in self.travel_preferences.split(',') if p.strip()]

    @property
    def total_estimated_cost(self):
        return (
            (self.estimated_transport_cost or 0)
            + (self.estimated_entry_cost or 0)
            + (self.estimated_permit_cost or 0)
            + (self.estimated_accommodation_cost or 0)
            + (self.estimated_other_cost or 0)
        )

    def __str__(self):
        return f"{self.title} - {self.user.username}"


class TripDay(models.Model):
    """
    Day-wise schedule container belonging to a SavedTrip.
    """
    trip = models.ForeignKey(SavedTrip, on_delete=models.CASCADE, related_name='days')
    day_number = models.PositiveIntegerField(default=1)
    planned_date = models.DateField(null=True, blank=True)
    start_location_name = models.CharField(max_length=200, blank=True)
    overnight_area = models.CharField(max_length=200, blank=True)
    distance_km = models.DecimalField(max_digits=8, decimal_places=2, default=0.0)
    travel_duration_min = models.IntegerField(default=0)
    estimated_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)
    route_geometry_json = models.JSONField(default=dict, blank=True)
    summary_notes = models.TextField(blank=True)

    class Meta:
        ordering = ['day_number']
        unique_together = ('trip', 'day_number')
        verbose_name = "Trip Day"
        verbose_name_plural = "Trip Days"

    def __str__(self):
        return f"{self.trip.title} - Day {self.day_number}"


class SavedTripStop(models.Model):
    """
    Ordered stop within a SavedTrip, linked optionally to a specific TripDay.
    """
    trip = models.ForeignKey(SavedTrip, on_delete=models.CASCADE, related_name='stops')
    trip_day = models.ForeignKey(TripDay, on_delete=models.SET_NULL, null=True, blank=True, related_name='stops')
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name='trip_stops')
    day_number = models.PositiveIntegerField(default=1, verbose_name="Planned Day")
    day_stop_order = models.PositiveIntegerField(default=1, verbose_name="Order Within Day")
    stop_order = models.PositiveIntegerField(default=1, verbose_name="Overall Stop Order")
    planned_arrival_time = models.TimeField(null=True, blank=True)
    planned_departure_time = models.TimeField(null=True, blank=True)
    visit_duration_min = models.PositiveIntegerField(default=90)
    leg_distance_km = models.DecimalField(max_digits=8, decimal_places=2, default=0.0)
    leg_duration_min = models.IntegerField(default=0)
    schedule_warning = models.TextField(blank=True)
    custom_notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['day_number', 'day_stop_order', 'stop_order']
        unique_together = ('trip', 'stop_order')
        indexes = [
            models.Index(fields=['trip', 'day_number', 'stop_order']),
        ]
        constraints = [
            models.UniqueConstraint(fields=['trip', 'destination'], name='unique_trip_destination_once'),
        ]
        verbose_name = "Trip Stop"
        verbose_name_plural = "Trip Stops"

    def __str__(self):
        return f"Day {self.day_number} Stop {self.stop_order}: {self.destination.name}"


class DestinationOperatingSchedule(models.Model):
    """
    Structured visiting schedule, closures, and audit tracking for a Kerala destination.
    """
    destination = models.OneToOneField(Destination, on_delete=models.CASCADE, related_name='operating_schedule')
    opening_time = models.TimeField(null=True, blank=True)
    closing_time = models.TimeField(null=True, blank=True)
    last_entry_time = models.TimeField(null=True, blank=True)
    weekly_closed_days = models.CharField(
        max_length=50,
        blank=True,
        help_text="Comma-separated 3-letter weekdays when closed, e.g. MON or WED,FRI"
    )
    recommended_duration_min = models.PositiveIntegerField(default=90)
    seasonal_notes = models.CharField(max_length=255, blank=True)
    is_temporarily_closed = models.BooleanField(default=False)
    closure_notice = models.TextField(blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    is_verified = models.BooleanField(default=False)
    last_verified_date = models.DateField(null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_schedules'
    )
    change_log = models.TextField(blank=True, help_text="Audit trail of admin schedule modifications")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Destination Operating Schedule"
        verbose_name_plural = "Destination Operating Schedules"

    def closed_weekday_indices(self):
        """Return Python weekday integers (0=Mon .. 6=Sun) listed in weekly_closed_days."""
        day_map = {'MON': 0, 'TUE': 1, 'WED': 2, 'THU': 3, 'FRI': 4, 'SAT': 5, 'SUN': 6}
        indices = set()
        for part in (self.weekly_closed_days or '').upper().split(','):
            code = part.strip()[:3]
            if code in day_map:
                indices.add(day_map[code])
        return indices

    def __str__(self):
        status = 'Verified' if self.is_verified else 'Unverified'
        return f"Schedule: {self.destination.name} ({status})"


class DestinationPermit(models.Model):
    """
    Official entry permit / online slot requirement metadata for forest and controlled sites.
    """
    class RequirementStatus(models.TextChoices):
        YES = 'YES', 'Yes - Permit / Advance Pass Required'
        NO = 'NO', 'No Special Permit Required'
        UNKNOWN = 'UNKNOWN', 'Permit Requirement Unknown'

    class FeeStatus(models.TextChoices):
        CONFIRMED = 'CONFIRMED', 'Confirmed Official Fee'
        ESTIMATED = 'ESTIMATED', 'Estimated Fee'
        UNKNOWN = 'UNKNOWN', 'Fee Not Available'

    destination = models.OneToOneField(Destination, on_delete=models.CASCADE, related_name='permit_detail')
    permit_required = models.CharField(max_length=15, choices=RequirementStatus.choices, default=RequirementStatus.UNKNOWN)
    permit_name = models.CharField(max_length=200, blank=True)
    issuing_authority = models.CharField(max_length=200, blank=True)
    booking_website = models.URLField(max_length=500, blank=True)
    booking_instructions = models.TextField(blank=True)
    required_documents = models.CharField(max_length=255, blank=True)
    permit_fee = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    fee_status = models.CharField(max_length=15, choices=FeeStatus.choices, default=FeeStatus.UNKNOWN)
    requires_advance_booking = models.BooleanField(default=False)
    last_verified_date = models.DateField(null=True, blank=True)
    source_url = models.URLField(max_length=500, blank=True)

    class Meta:
        verbose_name = "Destination Permit Detail"
        verbose_name_plural = "Destination Permit Details"

    def __str__(self):
        return f"Permit ({self.permit_required}): {self.destination.name}"


class DestinationEntryFee(models.Model):
    """
    Structured entry ticket and activity fee breakdown for trip cost summarization.
    """
    class FeeStatus(models.TextChoices):
        CONFIRMED = 'CONFIRMED', 'Confirmed Official Fee'
        ESTIMATED = 'ESTIMATED', 'Estimated Fee'
        UNKNOWN = 'UNKNOWN', 'Fee Not Available'

    destination = models.OneToOneField(Destination, on_delete=models.CASCADE, related_name='fee_detail')
    adult_fee = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    child_fee = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    foreigner_fee = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    activity_fee_estimate = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    activity_charges_note = models.CharField(max_length=255, blank=True)
    fee_status = models.CharField(max_length=15, choices=FeeStatus.choices, default=FeeStatus.UNKNOWN)
    fee_notes = models.TextField(blank=True)
    last_verified_date = models.DateField(null=True, blank=True)
    source_url = models.URLField(max_length=500, blank=True)

    class Meta:
        verbose_name = "Destination Entry Fee"
        verbose_name_plural = "Destination Entry Fees"

    def __str__(self):
        return f"Entry Fee ({self.fee_status}): {self.destination.name}"


class TripShare(models.Model):
    """
    Tokenized read-only public sharing configuration for a SavedTrip.
    Never exposes private tourist user emails, credentials, or phone numbers.
    """
    trip = models.OneToOneField(SavedTrip, on_delete=models.CASCADE, related_name='share_link')
    token = models.CharField(max_length=96, unique=True, default=generate_share_token, db_index=True)
    is_active = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Trip Share Link"
        verbose_name_plural = "Trip Share Links"

    def is_valid_now(self):
        if not self.is_active or self.revoked_at is not None:
            return False
        if self.expires_at and timezone.now() > self.expires_at:
            return False
        return True

    def __str__(self):
        return f"Share ({'Active' if self.is_valid_now() else 'Inactive'}): {self.trip.title}"


class FavoriteDestination(models.Model):
    """
    Tourist bookmarked / saved favourite Kerala destinations.
    """
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favorite_destinations')
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name='favorited_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'destination')
        ordering = ['-created_at']
        verbose_name = "Favourite Destination"
        verbose_name_plural = "Favourite Destinations"

    def __str__(self):
        return f"{self.user.username} ♥ {self.destination.name}"


class MapApiCache(models.Model):
    """
    Persistent response cache for routing (OSRM / Google Routes) and place discovery queries.
    Prevents excessive public/paid API requests.
    """
    cache_key = models.CharField(max_length=128, unique=True, db_index=True)
    provider = models.CharField(max_length=30, default='osrm')
    endpoint_type = models.CharField(max_length=40, default='route')
    payload_json = models.JSONField(default=dict)
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Map API Cache Entry"
        verbose_name_plural = "Map API Cache Entries"

    @classmethod
    def get_cached(cls, cache_key):
        entry = cls.objects.filter(cache_key=cache_key, expires_at__gt=timezone.now()).first()
        return entry.payload_json if entry else None

    @classmethod
    def set_cached(cls, cache_key, provider, endpoint_type, payload, ttl_minutes=360):
        cls.objects.update_or_create(
            cache_key=cache_key,
            defaults={
                'provider': provider,
                'endpoint_type': endpoint_type,
                'payload_json': payload,
                'expires_at': timezone.now() + timedelta(minutes=ttl_minutes),
            },
        )


class TransportHub(VerifiableDataModel):
    """
    Verified Kerala transport gateways (Airports, Railway Stations, KSRTC/Private Bus Terminals,
    Ferry Jetties, and Kochi Water Metro Terminals).
    """
    class HubType(models.TextChoices):
        AIRPORT = 'AIRPORT', 'Airport'
        RAILWAY = 'RAILWAY', 'Railway Station'
        KSRTC_BUS = 'KSRTC_BUS', 'KSRTC Bus Stand'
        PRIVATE_BUS = 'PRIVATE_BUS', 'Private Bus Terminal'
        FERRY_JETTY = 'FERRY_JETTY', 'Ferry / Boat Jetty'
        WATER_METRO = 'WATER_METRO', 'Water Metro Terminal'

    name = models.CharField(max_length=200)
    state = models.ForeignKey(StateOrUT, on_delete=models.PROTECT, null=True, blank=True, related_name='transport_hubs')
    district = models.ForeignKey(District, on_delete=models.CASCADE, related_name='transport_hubs')
    city = models.ForeignKey(City, on_delete=models.SET_NULL, null=True, blank=True, related_name='transport_hubs')
    hub_type = models.CharField(max_length=20, choices=HubType.choices, db_index=True)
    code = models.CharField(max_length=20, blank=True, help_text="IATA/IRCTC station code if applicable")
    locality = models.CharField(max_length=150, blank=True)
    address = models.CharField(max_length=255, blank=True)
    contact_info = models.CharField(max_length=200, blank=True)
    official_website = models.URLField(max_length=500, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

    class Meta:
        ordering = ['district__name', 'hub_type', 'name']
        unique_together = ('name', 'district', 'hub_type')
        indexes = [models.Index(fields=['hub_type', 'district'])]
        verbose_name = "Transport Hub"
        verbose_name_plural = "Transport Hubs"

    def clean(self):
        super().clean()
        validate_india_lat_lng(self.latitude, self.longitude)
        if self.code:
            norm_code = self.code.strip().upper()
            dup_qs = TransportHub.objects.filter(hub_type=self.hub_type, code__iexact=norm_code)
            if self.pk:
                dup_qs = dup_qs.exclude(pk=self.pk)
            if dup_qs.exists():
                raise ValidationError({'code': f'A {self.get_hub_type_display()} with code {norm_code} already exists.'})

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None and self.district_id and not self.state_id:
            self.state_id = self.district.state_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.get_hub_type_display()}, {self.district.name})"


class CoordinateAuditLog(models.Model):
    """
    Immutable staff audit log for destination GPS coordinate modifications.
    """
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name='coordinate_audits')
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    old_latitude = models.DecimalField(max_digits=9, decimal_places=6)
    old_longitude = models.DecimalField(max_digits=9, decimal_places=6)
    new_latitude = models.DecimalField(max_digits=9, decimal_places=6)
    new_longitude = models.DecimalField(max_digits=9, decimal_places=6)
    reason = models.CharField(max_length=255)
    source = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Coordinate Audit Log"
        verbose_name_plural = "Coordinate Audit Logs"

    def __str__(self):
        return f"{self.destination.name} ({self.old_latitude},{self.old_longitude} -> {self.new_latitude},{self.new_longitude})"


class AttractionSite(VerifiableDataModel):
    """Specific viewpoint, monument wing, temple shrine, or micro-site inside a Tourist Destination."""
    destination = models.ForeignKey(Destination, on_delete=models.CASCADE, related_name='attraction_sites')
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    site_type = models.CharField(max_length=80, blank=True, help_text="e.g. Viewpoint, Museum Wing, Waterfall Pool, Heritage Gate")
    description = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['destination__name', 'name']
        unique_together = ('destination', 'name')
        verbose_name = 'Individual Attraction / Site'
        verbose_name_plural = 'Individual Attractions & Sites'

    def __str__(self):
        return f'{self.name} ({self.destination.name})'


class StateProgress(models.Model):
    """
    Phase 8 Master Progress Tracking for each State & Union Territory across All-India expansion.
    Honesty rule: NEVER mark COMPLETED while verified district depth or GPS/source verification remains incomplete.
    """
    class ProgressStatus(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Not Started'
        RESEARCHING = 'RESEARCHING', 'Researching'
        DATA_COLLECTION = 'DATA_COLLECTION', 'Data Collection In Progress'
        IMPORT_IN_PROGRESS = 'IMPORT_IN_PROGRESS', 'Import In Progress'
        VALIDATION_IN_PROGRESS = 'VALIDATION_IN_PROGRESS', 'Validation In Progress'
        COMPLETED = 'COMPLETED', 'Completed'
        COMPLETED_WITH_PENDING = 'COMPLETED_WITH_PENDING', 'Completed With Pending Verification'
        FAILED = 'FAILED', 'Failed / Requires Attention'

    state = models.OneToOneField(
        StateOrUT, on_delete=models.CASCADE, related_name='progress_tracker'
    )
    status = models.CharField(
        max_length=32, choices=ProgressStatus.choices, default=ProgressStatus.NOT_STARTED, db_index=True
    )
    target_per_district = models.PositiveSmallIntegerField(default=50)
    git_commit_hash = models.CharField(max_length=40, blank=True)
    git_commit_message = models.CharField(max_length=255, blank=True)
    git_pushed = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    last_imported_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['state__region_type', 'state__name']
        verbose_name = 'State / UT Progress Tracker'
        verbose_name_plural = 'State / UT Progress Trackers'

    def __str__(self):
        return f"{self.state.name} [{self.get_status_display()}]"


class ImportBatch(models.Model):
    """
    Auditable import execution record supporting resumable state-wise and district-wise imports.
    """
    state = models.ForeignKey(StateOrUT, on_delete=models.CASCADE, related_name='import_batches')
    source_file = models.CharField(max_length=255)
    source_format = models.CharField(max_length=16, default='json')
    created_count = models.PositiveIntegerField(default=0)
    reused_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    skipped_bad_coords = models.PositiveIntegerField(default=0)
    unknown_districts_count = models.PositiveIntegerField(default=0)
    verified_after_import = models.PositiveIntegerField(default=0)
    pending_after_import = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=32, default='COMPLETED')
    summary_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Destination Import Batch'
        verbose_name_plural = 'Destination Import Batches'

    def __str__(self):
        return f"{self.state.code} Import ({self.created_at:%Y-%m-%d %H:%M}) +{self.created_count}"


class DistrictDiscoveryAudit(models.Model):
    """
    Section 6 Missing Tourist Places Audit System tracking district-by-district coverage
    across Famous, Lesser-Known, and Local attractions without capping at 50 places.
    """
    class CoverageStatus(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Research Not Started'
        IN_PROGRESS = 'IN_PROGRESS', 'Research In Progress'
        INITIAL_COMPLETE = 'INITIAL_COMPLETE', 'Initial Collection Complete'
        MISSING_AUDIT_COMPLETE = 'MISSING_AUDIT_COMPLETE', 'Missing Places Audit Complete'
        VERIFICATION_PENDING = 'VERIFICATION_PENDING', 'Verification Pending'
        VERIFIED = 'VERIFIED', 'Verified'
        NEEDS_MORE_RESEARCH = 'NEEDS_MORE_RESEARCH', 'Needs More Research'

    district = models.OneToOneField(
        District, on_delete=models.CASCADE, related_name='discovery_audit'
    )
    state = models.ForeignKey(
        StateOrUT, on_delete=models.CASCADE, related_name='district_audits'
    )
    existing_count = models.PositiveIntegerField(default=0)
    famous_discovered = models.PositiveIntegerField(default=0)
    famous_present = models.PositiveIntegerField(default=0)
    famous_missing = models.PositiveIntegerField(default=0)
    lesser_known_discovered = models.PositiveIntegerField(default=0)
    lesser_known_present = models.PositiveIntegerField(default=0)
    lesser_known_missing = models.PositiveIntegerField(default=0)
    local_discovered = models.PositiveIntegerField(default=0)
    local_present = models.PositiveIntegerField(default=0)
    local_missing = models.PositiveIntegerField(default=0)
    new_added = models.PositiveIntegerField(default=0)
    pending_verification_count = models.PositiveIntegerField(default=0)
    missing_gps_count = models.PositiveIntegerField(default=0)
    missing_image_count = models.PositiveIntegerField(default=0)
    research_sources = models.TextField(blank=True)
    audit_notes = models.TextField(blank=True)
    last_research_date = models.DateField(null=True, blank=True)
    coverage_status = models.CharField(
        max_length=32,
        choices=CoverageStatus.choices,
        default=CoverageStatus.NEEDS_MORE_RESEARCH,
        db_index=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['state__name', 'district__name']
        verbose_name = 'District Discovery & Missing-Places Audit'
        verbose_name_plural = 'District Discovery & Missing-Places Audits'

    def __str__(self):
        return f"{self.district.name} ({self.state.code}) — {self.get_coverage_status_display()}"
