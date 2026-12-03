from decimal import Decimal
import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core.models import validate_india_lat_lng
from destinations.models import City, Destination, District, SavedTrip, StateOrUT


def validate_stay_image(value):
    """Validate uploaded accommodation photograph format (.jpg/.jpeg/.png/.webp) and size (<= 5 MB)."""
    if not value:
        return
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in {'.jpg', '.jpeg', '.png', '.webp'}:
        raise ValidationError('Unsupported image format. Please upload JPG, PNG, or WEBP.')
    if getattr(value, 'size', 0) > 5 * 1024 * 1024:
        raise ValidationError('Image file exceeds maximum allowed size of 5 MB.')


class AccommodationVerificationStatus(models.TextChoices):
    VERIFIED = 'VERIFIED', 'Verified (Confirmed Official / Accredited Source)'
    PENDING = 'PENDING', 'Pending (Awaiting Staff Verification)'
    EXPIRED = 'EXPIRED', 'Expired (Requires Re-verification)'
    REJECTED = 'REJECTED', 'Rejected (Excluded from Tourist Results)'


class AccommodationDataSource(models.Model):
    """Registry of inspected Kerala accommodation portals, government bodies, and directories."""

    class AuthorityType(models.TextChoices):
        STATE_CORP = 'STATE_CORP', 'State Tourism Corporation (KTDC)'
        GOVT_DEPT = 'GOVT_DEPT', 'Department of Tourism / DTPC'
        FOREST_ECO = 'FOREST_ECO', 'Kerala Forest & Eco-Tourism'
        HOMESTAY_CLASS = 'HOMESTAY_CLASS', 'Kerala Tourism Accredited Homestay'
        HOUSEBOAT_AUTH = 'HOUSEBOAT_AUTH', 'Authorized Houseboat Registry'
        PRIVATE_PORTAL = 'PRIVATE_PORTAL', 'Verified Property Official Portal'

    name = models.CharField(max_length=180, unique=True)
    authority_type = models.CharField(max_length=25, choices=AuthorityType.choices)
    base_url = models.URLField(max_length=500, blank=True)
    api_available = models.BooleanField(
        default=False,
        help_text='True only when a genuine authorized inventory/booking API is configured.',
    )
    provides_live_availability = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    coverage_notes = models.CharField(max_length=255, blank=True)
    terms_notes = models.TextField(blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Accommodation Data Source'
        verbose_name_plural = 'Accommodation Data Sources'

    def __str__(self):
        return f'{self.name} ({self.get_authority_type_display()})'


class AccommodationCategory(models.Model):
    """All 14 standardized Kerala accommodation categories mapped cleanly to 7 map icon groups."""

    class MapMarkerGroup(models.TextChoices):
        HOTEL = 'HOTEL', 'Hotels & Lodges'
        RESORT = 'RESORT', 'Resorts'
        HOMESTAY = 'HOMESTAY', 'Homestays & Guest Houses'
        KTDC = 'KTDC', 'KTDC & Govt Stays'
        FOREST_ECO = 'FOREST_ECO', 'Forest & Eco-Lodges'
        HOUSEBOAT = 'HOUSEBOAT', 'Houseboats & Backwater'
        CAMPSITE = 'CAMPSITE', 'Campsites & Nature Stays'

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    icon = models.CharField(max_length=60, default='bi-building')
    map_marker_group = models.CharField(
        max_length=20, choices=MapMarkerGroup.choices, default=MapMarkerGroup.HOTEL, db_index=True
    )
    placeholder_image = models.CharField(
        max_length=255,
        default='/static/images/fallbacks/default-kerala.svg',
        help_text='Verified local SVG fallback when no verified property photograph exists.',
    )
    description = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveSmallIntegerField(default=10)

    class Meta:
        ordering = ['display_order', 'name']
        verbose_name = 'Accommodation Category'
        verbose_name_plural = 'Accommodation Categories'

    def __str__(self):
        return self.name


class AccommodationFacility(models.Model):
    """Verified guest facilities and accessibility features."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    icon = models.CharField(max_length=60, default='bi-check2-circle')
    is_accessibility_feature = models.BooleanField(default=False)

    class Meta:
        ordering = ['name']
        verbose_name = 'Accommodation Facility'
        verbose_name_plural = 'Accommodation Facilities'

    def __str__(self):
        return self.name


class Accommodation(models.Model):
    """Verified or auditable Kerala stay record adhering to strict non-fabrication policy."""

    name = models.CharField(max_length=220)
    slug = models.SlugField(max_length=240, unique=True)
    category = models.ForeignKey(
        AccommodationCategory, on_delete=models.PROTECT, related_name='accommodations'
    )
    state = models.ForeignKey(
        StateOrUT, on_delete=models.PROTECT, null=True, blank=True, related_name='accommodations'
    )
    district = models.ForeignKey(
        District, on_delete=models.PROTECT, related_name='accommodations'
    )
    city = models.ForeignKey(
        City, on_delete=models.SET_NULL, null=True, blank=True, related_name='accommodations'
    )
    data_source = models.ForeignKey(
        AccommodationDataSource, on_delete=models.SET_NULL, null=True, blank=True, related_name='accommodations'
    )
    provider_name = models.CharField(
        max_length=180,
        blank=True,
        help_text='e.g. KTDC, DTPC, Kerala Forest Dept, Accredited Homestay Owner',
    )
    locality = models.CharField(max_length=150, blank=True)
    full_address = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    description = models.TextField()

    facilities = models.ManyToManyField(AccommodationFacility, blank=True, related_name='accommodations')
    has_ac = models.BooleanField(default=False, verbose_name='Air Conditioning Available')
    has_attached_bathroom = models.BooleanField(default=True, verbose_name='Attached Bathroom')
    has_food_facility = models.BooleanField(default=False, verbose_name='Food / Restaurant Available')
    has_parking = models.BooleanField(default=False, verbose_name='Parking Available')
    is_family_friendly = models.BooleanField(default=True, verbose_name='Family Friendly')
    is_wheelchair_accessible = models.BooleanField(default=False, verbose_name='Wheelchair Accessible')
    accessibility_info = models.CharField(max_length=255, blank=True)

    check_in_time = models.CharField(max_length=80, blank=True, help_text='Blank displays as Not available')
    check_out_time = models.CharField(max_length=80, blank=True, help_text='Blank displays as Not available')
    cancellation_policy = models.TextField(blank=True, help_text='Blank displays as Not available')
    booking_enquiry_notes = models.CharField(max_length=255, blank=True)

    contact_number = models.CharField(max_length=150, blank=True)
    official_email = models.EmailField(blank=True)
    official_website = models.URLField(max_length=500, blank=True)
    booking_url = models.URLField(max_length=500, blank=True)
    registration_number = models.CharField(max_length=120, blank=True)

    main_image = models.ImageField(
        upload_to='accommodations/', blank=True, null=True, validators=[validate_stay_image]
    )
    main_image_url = models.URLField(max_length=500, blank=True)
    image_caption = models.CharField(max_length=255, blank=True)
    image_attribution = models.CharField(max_length=255, blank=True)

    # Mandatory Verification Audit Trail Fields
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(max_length=500, blank=True)
    verification_status = models.CharField(
        max_length=20,
        choices=AccommodationVerificationStatus.choices,
        default=AccommodationVerificationStatus.PENDING,
        db_index=True,
    )
    last_verified_date = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='verified_accommodation_records',
    )
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['district__name', 'name']
        unique_together = ('name', 'district')
        indexes = [
            models.Index(fields=['district', 'verification_status']),
            models.Index(fields=['category', 'verification_status']),
        ]
        verbose_name = 'Kerala Accommodation'
        verbose_name_plural = 'Kerala Accommodations'

    def clean(self):
        super().clean()
        validate_india_lat_lng(self.latitude, self.longitude)

    def save(self, *args, **kwargs):
        if kwargs.get('update_fields') is None and self.district_id and not self.state_id:
            self.state_id = self.district.state_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.name} ({self.district.name})'

    def get_absolute_url(self):
        return reverse('accommodations:detail', kwargs={'slug': self.slug})

    @property
    def is_currently_valid(self):
        if self.verification_status == AccommodationVerificationStatus.VERIFIED:
            if self.valid_until and self.valid_until < timezone.now().date():
                return False
            return True
        return False

    @property
    def status_badge_class(self):
        return {
            AccommodationVerificationStatus.VERIFIED: 'bg-success',
            AccommodationVerificationStatus.PENDING: 'bg-warning text-dark',
            AccommodationVerificationStatus.EXPIRED: 'bg-danger',
            AccommodationVerificationStatus.REJECTED: 'bg-dark',
        }.get(self.verification_status, 'bg-secondary')

    @property
    def display_image_url(self):
        if self.main_image:
            return self.main_image.url
        if self.main_image_url:
            return self.main_image_url
        return self.fallback_image_url

    @property
    def fallback_image_url(self):
        if self.category_id and self.category.placeholder_image:
            return self.category.placeholder_image
        return '/static/images/fallbacks/default-kerala.svg'

    @property
    def has_verified_photo(self):
        return bool(self.main_image or self.main_image_url)

    @property
    def lowest_verified_pricing(self):
        """Return lowest current Pricing row with non-null published_price, or None if unavailable."""
        prices = [
            p for rt in self.room_types.all() for p in rt.pricings.all()
            if p.is_current and p.published_price is not None
        ]
        if not prices:
            return None
        prices.sort(key=lambda item: item.published_price)
        return prices[0]

    @property
    def directions_url(self):
        return (
            f'https://www.openstreetmap.org/?mlat={float(self.latitude):.6f}'
            f'&mlon={float(self.longitude):.6f}#map=16/{float(self.latitude):.6f}/{float(self.longitude):.6f}'
        )


class AccommodationRoomType(models.Model):
    """Specific room / unit type offered inside an Accommodation property."""

    class RoomCategory(models.TextChoices):
        SINGLE = 'SINGLE', 'Single Room'
        DOUBLE = 'DOUBLE', 'Double Room'
        DELUXE = 'DELUXE', 'Deluxe Room'
        PREMIUM = 'PREMIUM', 'Premium Room'
        FAMILY = 'FAMILY', 'Family Room'
        SUITE = 'SUITE', 'Suite'
        DORMITORY = 'DORMITORY', 'Dormitory'
        COTTAGE = 'COTTAGE', 'Cottage'
        TENT = 'TENT', 'Tent / Camp'
        HOUSEBOAT = 'HOUSEBOAT', 'Houseboat Cabin / Charter'

    accommodation = models.ForeignKey(
        Accommodation, on_delete=models.CASCADE, related_name='room_types'
    )
    room_category = models.CharField(
        max_length=20, choices=RoomCategory.choices, default=RoomCategory.DOUBLE
    )
    room_name = models.CharField(max_length=160)
    max_occupancy = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1)])
    max_adults = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1)])
    max_children = models.PositiveSmallIntegerField(default=1)
    number_of_beds = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    bed_configuration = models.CharField(max_length=100, blank=True)
    total_rooms_count = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text='Null renders as Not available'
    )
    has_ac = models.BooleanField(default=False)
    has_attached_bathroom = models.BooleanField(default=True)
    is_accessible = models.BooleanField(default=False)
    facilities_summary = models.CharField(max_length=255, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['accommodation', 'max_occupancy', 'room_name']
        unique_together = ('accommodation', 'room_name')
        verbose_name = 'Accommodation Room Type'
        verbose_name_plural = 'Accommodation Room Types'

    def __str__(self):
        return f'{self.accommodation.name} — {self.room_name} ({self.get_room_category_display()})'


class AccommodationPricing(models.Model):
    """Transparent tariff row strictly distinguishing per-room vs per-person vs unavailable."""

    class PriceBasis(models.TextChoices):
        PER_ROOM_NIGHT = 'PER_ROOM_NIGHT', 'Per Room / Night'
        PER_PERSON_NIGHT = 'PER_PERSON_NIGHT', 'Per Person / Night'
        PER_HOUSEBOAT_TRIP = 'PER_HOUSEBOAT_TRIP', 'Per Houseboat Charter / Night'
        UNSPECIFIED = 'UNSPECIFIED', 'Basis Unspecified (Verify Property)'

    class PriceNature(models.TextChoices):
        PUBLISHED_TARIFF = 'PUBLISHED_TARIFF', 'Official Published Tariff'
        INDICATIVE_RANGE = 'INDICATIVE_RANGE', 'Indicative Reference Rate'
        SEASONAL_TARIFF = 'SEASONAL_TARIFF', 'Seasonal Published Tariff'
        UNAVAILABLE = 'UNAVAILABLE', 'Tariff Currently Unavailable'

    class MealInclusion(models.TextChoices):
        ROOM_ONLY = 'ROOM_ONLY', 'Room Only'
        BREAKFAST_INCLUDED = 'BREAKFAST_INCLUDED', 'Breakfast Included'
        ALL_MEALS = 'ALL_MEALS', 'Breakfast & Meals Included'
        NOT_AVAILABLE = 'NOT_AVAILABLE', 'Not available'

    room_type = models.ForeignKey(
        AccommodationRoomType, on_delete=models.CASCADE, related_name='pricings'
    )
    published_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    max_seasonal_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    price_basis = models.CharField(
        max_length=25, choices=PriceBasis.choices, default=PriceBasis.PER_ROOM_NIGHT
    )
    price_nature = models.CharField(
        max_length=25, choices=PriceNature.choices, default=PriceNature.UNAVAILABLE
    )
    seasonal_label = models.CharField(max_length=120, blank=True)
    tax_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    tax_notes = models.CharField(max_length=200, blank=True, default='Applicable GST/taxes as per government slab')
    meal_inclusion = models.CharField(
        max_length=25, choices=MealInclusion.choices, default=MealInclusion.NOT_AVAILABLE
    )
    additional_charges = models.CharField(max_length=255, blank=True)
    price_source = models.CharField(max_length=200, blank=True)
    price_source_url = models.URLField(max_length=500, blank=True)
    is_current = models.BooleanField(default=True)
    last_updated_date = models.DateField(default=timezone.now)

    class Meta:
        ordering = ['room_type', 'published_price', 'id']
        verbose_name = 'Accommodation Pricing'
        verbose_name_plural = 'Accommodation Pricings'

    def clean(self):
        super().clean()
        if (
            self.published_price is not None
            and self.max_seasonal_price is not None
            and self.max_seasonal_price < self.published_price
        ):
            raise ValidationError({'max_seasonal_price': 'Max seasonal price cannot be less than published price.'})

    def compute_cost(self, nights=1, rooms=1, travellers=1):
        """Compute stay subtotal cleanly honoring price_basis; returns None when price/basis is unavailable."""
        if self.published_price is None or self.price_basis == self.PriceBasis.UNSPECIFIED:
            return None
        nights = max(1, int(nights or 1))
        rooms = max(1, int(rooms or 1))
        travellers = max(1, int(travellers or 1))
        if self.price_basis in (self.PriceBasis.PER_ROOM_NIGHT, self.PriceBasis.PER_HOUSEBOAT_TRIP):
            return (self.published_price * nights * rooms).quantize(Decimal('0.01'))
        if self.price_basis == self.PriceBasis.PER_PERSON_NIGHT:
            return (self.published_price * nights * travellers).quantize(Decimal('0.01'))
        return None

    def __str__(self):
        p_str = f'Rs. {self.published_price}' if self.published_price is not None else 'Not available'
        return f'{self.room_type.room_name}: {p_str} ({self.get_price_basis_display()})'


class AccommodationImage(models.Model):
    """Gallery photographs for a verified stay with validation and source/license attribution."""

    accommodation = models.ForeignKey(
        Accommodation, on_delete=models.CASCADE, related_name='gallery_images'
    )
    image = models.ImageField(
        upload_to='accommodations/gallery/', blank=True, null=True, validators=[validate_stay_image]
    )
    image_url = models.URLField(max_length=500, blank=True)
    caption = models.CharField(max_length=255, blank=True)
    source_name = models.CharField(max_length=200, blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    license_info = models.CharField(max_length=150, blank=True)
    attribution = models.CharField(max_length=200, blank=True)
    is_verified_photo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'Accommodation Gallery Image'
        verbose_name_plural = 'Accommodation Gallery Images'

    @property
    def display_url(self):
        if self.image:
            return self.image.url
        return self.image_url or self.accommodation.fallback_image_url

    def __str__(self):
        return f'Photo for {self.accommodation.name}'


class AccommodationAvailability(models.Model):
    """Tracks availability integration truth; defaults to external portal / direct enquiry."""

    class AvailabilityMode(models.TextChoices):
        EXTERNAL_PORTAL_ONLY = 'EXTERNAL_PORTAL_ONLY', 'Verify on Official Booking Portal'
        ON_ENQUIRY_ONLY = 'ON_ENQUIRY_ONLY', 'Contact Property Directly'
        LIVE_API_CONFIRMED = 'LIVE_API_CONFIRMED', 'Live Partner API Integrated'
        SEASONAL_CLOSED = 'SEASONAL_CLOSED', 'Temporarily / Seasonally Closed'

    accommodation = models.ForeignKey(
        Accommodation, on_delete=models.CASCADE, related_name='availability_records'
    )
    room_type = models.ForeignKey(
        AccommodationRoomType, on_delete=models.SET_NULL, null=True, blank=True, related_name='availability_records'
    )
    availability_mode = models.CharField(
        max_length=30, choices=AvailabilityMode.choices, default=AvailabilityMode.EXTERNAL_PORTAL_ONLY
    )
    is_live_api_verified = models.BooleanField(default=False)
    status_message = models.CharField(
        max_length=255,
        default='Live room availability is currently unavailable. Please confirm on the official portal or contact the property.',
    )
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    last_checked_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-last_checked_at']
        verbose_name = 'Accommodation Availability Record'
        verbose_name_plural = 'Accommodation Availability Records'

    def __str__(self):
        return f'{self.accommodation.name}: {self.get_availability_mode_display()}'


class TouristFavouriteAccommodation(models.Model):
    """Private saved favourite accommodations for a logged-in tourist."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favourite_accommodations'
    )
    accommodation = models.ForeignKey(
        Accommodation, on_delete=models.CASCADE, related_name='favourited_by'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = ('user', 'accommodation')
        verbose_name = 'Tourist Favourite Accommodation'
        verbose_name_plural = 'Tourist Favourite Accommodations'

    def __str__(self):
        return f'{self.user.username} ❤️ {self.accommodation.name}'


class TripAccommodation(models.Model):
    """Associates a verified stay with a SavedTrip without double-counting multi-night charges."""

    class CostScope(models.TextChoices):
        TOTAL_BOOKING = 'TOTAL_BOOKING', 'Total Stay Amount (All Nights & Rooms)'
        PER_NIGHT_PER_ROOM = 'PER_NIGHT_PER_ROOM', 'Per Room Per Night'
        PER_NIGHT_GROUP = 'PER_NIGHT_GROUP', 'Per Night (Whole Group / Unit)'
        PER_PERSON_NIGHT = 'PER_PERSON_NIGHT', 'Per Person Per Night'
        UNAVAILABLE = 'UNAVAILABLE', 'Cost Not Entered / Unavailable'

    trip = models.ForeignKey(
        SavedTrip, on_delete=models.CASCADE, related_name='accommodation_stays'
    )
    accommodation = models.ForeignKey(
        Accommodation, on_delete=models.PROTECT, related_name='trip_links'
    )
    room_type = models.ForeignKey(
        AccommodationRoomType, on_delete=models.SET_NULL, null=True, blank=True, related_name='trip_links'
    )
    check_in_date = models.DateField(null=True, blank=True)
    check_out_date = models.DateField(null=True, blank=True)
    start_day_number = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    end_day_number = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1)])
    rooms_count = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    nights_count = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    pricing_scope = models.CharField(
        max_length=25, choices=CostScope.choices, default=CostScope.TOTAL_BOOKING
    )
    entered_cost = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    cost_basis_note = models.CharField(max_length=150, blank=True, default='User Entered')
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['trip', 'start_day_number', 'id']
        verbose_name = 'Trip Accommodation Stay'
        verbose_name_plural = 'Trip Accommodation Stays'

    def clean(self):
        super().clean()
        if self.check_in_date and self.check_out_date and self.check_out_date <= self.check_in_date:
            raise ValidationError({'check_out_date': 'Check-out date must be after check-in date.'})
        if self.end_day_number < self.start_day_number:
            raise ValidationError({'end_day_number': 'End day cannot be earlier than start day.'})

    def save(self, *args, **kwargs):
        if self.check_in_date and self.check_out_date and self.check_out_date > self.check_in_date:
            self.nights_count = (self.check_out_date - self.check_in_date).days
        else:
            self.nights_count = max(1, int(self.nights_count or 1))
        super().save(*args, **kwargs)

    def total_stay_cost(self, travellers=1):
        """Returns exact total for this stay without double-counting TOTAL_BOOKING vs nightly rates."""
        if self.entered_cost is None or self.pricing_scope == self.CostScope.UNAVAILABLE:
            return None
        nights = max(1, int(self.nights_count or 1))
        rooms = max(1, int(self.rooms_count or 1))
        pax = max(1, int(travellers or 1))
        if self.pricing_scope == self.CostScope.TOTAL_BOOKING:
            return self.entered_cost.quantize(Decimal('0.01'))
        if self.pricing_scope == self.CostScope.PER_NIGHT_PER_ROOM:
            return (self.entered_cost * nights * rooms).quantize(Decimal('0.01'))
        if self.pricing_scope == self.CostScope.PER_NIGHT_GROUP:
            return (self.entered_cost * nights).quantize(Decimal('0.01'))
        if self.pricing_scope == self.CostScope.PER_PERSON_NIGHT:
            return (self.entered_cost * nights * pax).quantize(Decimal('0.01'))
        return None

    def cost_per_night(self, travellers=1):
        total = self.total_stay_cost(travellers=travellers)
        if total is None:
            return None
        return (total / max(1, int(self.nights_count or 1))).quantize(Decimal('0.01'))

    def __str__(self):
        return f'{self.trip.title}: {self.accommodation.name} ({self.nights_count} night(s))'


class AccommodationVerificationHistory(models.Model):
    """Immutable audit trail for administrator changes to stays, rooms, pricing, and verification status."""

    accommodation = models.ForeignKey(
        Accommodation, on_delete=models.SET_NULL, null=True, blank=True, related_name='verification_logs'
    )
    entity_type = models.CharField(max_length=40, default='ACCOMMODATION', db_index=True)
    entity_id = models.PositiveIntegerField()
    entity_label = models.CharField(max_length=220)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    old_status = models.CharField(max_length=30, blank=True)
    new_status = models.CharField(max_length=30, blank=True)
    change_summary = models.TextField()
    source_reference = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['entity_type', 'entity_id', '-created_at'])]
        verbose_name = 'Accommodation Verification Audit Entry'
        verbose_name_plural = 'Accommodation Verification Audit Entries'

    def __str__(self):
        return f'[{self.entity_type} #{self.entity_id}] {self.entity_label} ({self.new_status})'
