from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from core.models import VerifiableDataModel
from destinations.models import Destination, District, SavedTrip, TransportHub


class TransportMode(models.TextChoices):
    BUS = 'BUS', 'Bus (KSRTC / State Bus)'
    TRAIN = 'TRAIN', 'Train (Indian Railways)'
    FLIGHT = 'FLIGHT', 'Flight (Airport)'
    TAXI = 'TAXI', 'Taxi / Cab'
    AUTO = 'AUTO', 'Auto-Rickshaw'
    JEEP = 'JEEP', 'Authorized Local 4x4 / Jeep'
    FERRY = 'FERRY', 'Ferry / Boat'
    WATER_METRO = 'WATER_METRO', 'Kochi Water Metro'
    PRIVATE_VEHICLE = 'PRIVATE_VEHICLE', 'Private Vehicle'
    WALKING = 'WALKING', 'Walking'


class DataBasisChoices(models.TextChoices):
    OFFICIAL_SCHEDULE = 'OFFICIAL_SCHEDULE', 'Official Authority Record'
    HISTORICAL_FARE = 'HISTORICAL_FARE', 'Historical Verified Fare'
    ESTIMATED_FARE = 'ESTIMATED_FARE', 'Estimated Reference'
    USER_ENTERED = 'USER_ENTERED', 'User Entered'
    LIVE = 'LIVE', 'Live Provider Feed'
    UNAVAILABLE = 'UNAVAILABLE', 'Live Data Unavailable'


class FareScopeChoices(models.TextChoices):
    PER_PERSON = 'PER_PERSON', 'Per Person'
    PER_VEHICLE = 'PER_VEHICLE', 'Per Vehicle / Group'
    UNSPECIFIED = 'UNSPECIFIED', 'Scope Unspecified (Verify Provider)'


class TransportDataSource(models.Model):
    """Registry of inspected official Kerala transport authorities, APIs, and terms."""

    class AuthorityType(models.TextChoices):
        STATE_BUS = 'STATE_BUS', 'State Road Transport (KSRTC)'
        RAILWAY = 'RAILWAY', 'Railways (Indian Railways / IRCTC)'
        AIRPORT = 'AIRPORT', 'Airport Authority'
        WATERWAY = 'WATERWAY', 'Inland Water Transport (KMRL Water Metro / SWTD)'
        ROUTING_ENGINE = 'ROUTING_ENGINE', 'Road Geometry / Geocode Engine'
        DTPC_LOCAL = 'DTPC_LOCAL', 'District Tourism Promotion Council / Authorized Local'

    name = models.CharField(max_length=150, unique=True)
    authority_type = models.CharField(max_length=25, choices=AuthorityType.choices)
    base_url = models.URLField(max_length=500, blank=True)
    api_available = models.BooleanField(
        default=False,
        help_text='True only when an authorized public or keyed machine API is configured.',
    )
    provides_live_schedules = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    coverage_notes = models.CharField(max_length=255, blank=True)
    terms_notes = models.TextField(blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Transport Data Source'
        verbose_name_plural = 'Transport Data Sources'

    def __str__(self):
        return f'{self.name} ({self.get_authority_type_display()})'


class TransportProvider(VerifiableDataModel):
    """Authorized transport operator (e.g. KSRTC, Southern Railway, Water Metro, SWTD, CIAL)."""

    name = models.CharField(max_length=180, unique=True)
    code = models.CharField(max_length=30, blank=True, db_index=True)
    provider_type = models.CharField(max_length=25, choices=TransportMode.choices, db_index=True)
    data_source = models.ForeignKey(
        TransportDataSource, on_delete=models.SET_NULL, null=True, blank=True, related_name='providers'
    )
    booking_url = models.URLField(max_length=500, blank=True)
    helpline = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Transport Provider'
        verbose_name_plural = 'Transport Providers'

    def __str__(self):
        return f'{self.name} ({self.get_provider_type_display()})'


class TransportRoute(VerifiableDataModel):
    """Verified public transit corridor or documented transport connection between hubs/regions."""

    code = models.CharField(max_length=60, unique=True, db_index=True)
    name = models.CharField(max_length=220)
    mode = models.CharField(max_length=25, choices=TransportMode.choices, db_index=True)
    provider = models.ForeignKey(
        TransportProvider, on_delete=models.SET_NULL, null=True, blank=True, related_name='routes'
    )
    origin_hub = models.ForeignKey(
        TransportHub, on_delete=models.CASCADE, related_name='outbound_routes'
    )
    destination_hub = models.ForeignKey(
        TransportHub, on_delete=models.CASCADE, related_name='inbound_routes'
    )
    service_type = models.CharField(
        max_length=120,
        blank=True,
        help_text='e.g. Super Fast / Low Floor AC / Swift Deluxe / Electric Ferry',
    )
    distance_km = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    estimated_duration_min = models.PositiveIntegerField(null=True, blank=True)
    booking_url = models.URLField(max_length=500, blank=True)
    schedule_notice = models.CharField(
        max_length=255,
        blank=True,
        default='Verify live departure timings with the official transport authority.',
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['mode', 'name']
        indexes = [models.Index(fields=['mode', 'origin_hub', 'destination_hub'])]
        constraints = [
            models.CheckConstraint(
                condition=~Q(origin_hub=models.F('destination_hub')),
                name='transportroute_distinct_endpoints',
            ),
        ]
        verbose_name = 'Transport Route'
        verbose_name_plural = 'Transport Routes'

    def clean(self):
        super().clean()
        if self.origin_hub_id and self.destination_hub_id and self.origin_hub_id == self.destination_hub_id:
            raise ValidationError('Origin hub and destination hub must be different.')

    def __str__(self):
        return f'{self.name} [{self.get_mode_display()}]'


class TransportRouteStop(models.Model):
    """Verified ordered stop along a TransportRoute."""

    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name='stops')
    stop_order = models.PositiveIntegerField(default=1)
    hub = models.ForeignKey(
        TransportHub, on_delete=models.SET_NULL, null=True, blank=True, related_name='route_stops'
    )
    stop_name = models.CharField(max_length=180)
    district = models.ForeignKey(District, on_delete=models.SET_NULL, null=True, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    arrival_offset_min = models.PositiveIntegerField(null=True, blank=True)
    is_verified_stop = models.BooleanField(default=True)

    class Meta:
        ordering = ['route', 'stop_order']
        unique_together = ('route', 'stop_order')
        verbose_name = 'Transport Route Stop'
        verbose_name_plural = 'Transport Route Stops'

    def __str__(self):
        return f'{self.route.code} #{self.stop_order}: {self.stop_name}'


class TransportSchedule(VerifiableDataModel):
    """Optional verified schedule entry; leaves times null rather than inventing fake departures."""

    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name='schedules')
    schedule_label = models.CharField(max_length=160, default='Scheduled Service Reference')
    departure_time = models.TimeField(null=True, blank=True)
    arrival_time = models.TimeField(null=True, blank=True)
    operating_days = models.CharField(max_length=100, blank=True, default='Check official timetable')
    frequency_note = models.CharField(max_length=220, blank=True)
    schedule_basis = models.CharField(
        max_length=25, choices=DataBasisChoices.choices, default=DataBasisChoices.UNAVAILABLE
    )

    class Meta:
        ordering = ['route', 'departure_time', 'id']
        verbose_name = 'Transport Schedule'
        verbose_name_plural = 'Transport Schedules'

    def __str__(self):
        dep = self.departure_time.strftime('%H:%M') if self.departure_time else 'Check Operator'
        return f'{self.route.name} ({dep} - {self.get_schedule_basis_display()})'


class TransportFare(VerifiableDataModel):
    """Transparent transport fare record separating official, historical, estimated, and manual fares."""

    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name='fares')
    fare_class = models.CharField(max_length=100, default='Standard')
    amount_inr = models.DecimalField(
        max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    fare_basis = models.CharField(
        max_length=25, choices=DataBasisChoices.choices, default=DataBasisChoices.UNAVAILABLE
    )
    charge_scope = models.CharField(
        max_length=20, choices=FareScopeChoices.choices, default=FareScopeChoices.UNSPECIFIED
    )
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['route', 'amount_inr', 'id']
        verbose_name = 'Transport Fare'
        verbose_name_plural = 'Transport Fares'

    def __str__(self):
        price = f'Rs. {self.amount_inr}' if self.amount_inr is not None else 'Fare Unavailable'
        return f'{self.route.name} - {self.fare_class}: {price} ({self.get_fare_basis_display()})'


class DestinationTransportConnection(VerifiableDataModel):
    """Verified last-mile connectivity and vehicle-access rules for a tourist destination."""

    destination = models.ForeignKey(
        Destination, on_delete=models.CASCADE, related_name='transport_connections'
    )
    hub = models.ForeignKey(
        TransportHub, on_delete=models.SET_NULL, null=True, blank=True, related_name='destination_links'
    )
    mode = models.CharField(max_length=25, choices=TransportMode.choices, default=TransportMode.BUS)
    last_mile_options = models.CharField(
        max_length=255,
        help_text='Verified onward modes, e.g. Local bus, Auto-rickshaw, Authorised Jeep',
    )
    estimated_last_mile_fare_note = models.CharField(max_length=255, blank=True)
    requires_special_vehicle = models.BooleanField(default=False)
    special_vehicle_note = models.TextField(blank=True)
    access_warning = models.TextField(blank=True)
    official_guidance_url = models.URLField(max_length=500, blank=True)

    class Meta:
        ordering = ['destination__name', 'mode']
        unique_together = ('destination', 'hub', 'mode')
        verbose_name = 'Destination Last-Mile Connection'
        verbose_name_plural = 'Destination Last-Mile Connections'

    def __str__(self):
        return f'{self.destination.name} <- {self.hub.name if self.hub else "Local"} ({self.mode})'


class TripTransportSegment(models.Model):
    """Multi-modal transport leg saved inside a tourist's SavedTrip with fare/source transparency."""

    class DistanceBasis(models.TextChoices):
        ROAD_NETWORK = 'ROAD_NETWORK', 'OSRM / Google Road Network'
        STRAIGHT_LINE = 'STRAIGHT_LINE', 'Straight-Line (Haversine Only)'
        ROUTE_RECORD = 'ROUTE_RECORD', 'Verified Corridor Record'

    trip = models.ForeignKey(
        SavedTrip, on_delete=models.CASCADE, related_name='transport_segments'
    )
    segment_order = models.PositiveIntegerField(default=1)
    mode = models.CharField(max_length=25, choices=TransportMode.choices, default=TransportMode.BUS)
    origin_label = models.CharField(max_length=200)
    destination_label = models.CharField(max_length=200)
    origin_hub = models.ForeignKey(
        TransportHub, on_delete=models.SET_NULL, null=True, blank=True, related_name='trip_origin_segments'
    )
    destination_hub = models.ForeignKey(
        TransportHub, on_delete=models.SET_NULL, null=True, blank=True, related_name='trip_dest_segments'
    )
    origin_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    origin_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    destination_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    destination_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    transport_route = models.ForeignKey(
        TransportRoute, on_delete=models.SET_NULL, null=True, blank=True, related_name='trip_segments'
    )
    provider_name = models.CharField(max_length=150, blank=True)
    distance_km = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    distance_basis = models.CharField(
        max_length=20, choices=DistanceBasis.choices, default=DistanceBasis.ROAD_NETWORK
    )
    duration_min = models.PositiveIntegerField(null=True, blank=True)
    fare_amount = models.DecimalField(
        max_digits=9, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    fare_basis = models.CharField(
        max_length=25, choices=DataBasisChoices.choices, default=DataBasisChoices.UNAVAILABLE
    )
    charge_scope = models.CharField(
        max_length=20, choices=FareScopeChoices.choices, default=FareScopeChoices.PER_PERSON
    )
    booking_url = models.URLField(max_length=500, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['trip', 'segment_order', 'id']
        verbose_name = 'Trip Transport Segment'
        verbose_name_plural = 'Trip Transport Segments'

    def total_group_fare(self, travellers=1):
        """Calculate total fare according to explicit charge_scope without guessing."""
        if self.fare_amount is None:
            return None
        t_count = max(1, int(travellers or 1))
        if self.charge_scope == FareScopeChoices.PER_PERSON:
            return self.fare_amount * t_count
        return self.fare_amount

    def __str__(self):
        return f'{self.trip.title} #{self.segment_order}: {self.origin_label} -> {self.destination_label} ({self.mode})'


class TransportVerificationHistory(models.Model):
    """Immutable audit trail for administrator changes to hubs, routes, fares, and schedules."""

    entity_type = models.CharField(max_length=40, db_index=True)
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
        verbose_name = 'Transport Verification Audit Entry'
        verbose_name_plural = 'Transport Verification Audit Entries'

    def __str__(self):
        return f'[{self.entity_type} #{self.entity_id}] {self.entity_label} ({self.new_status})'
