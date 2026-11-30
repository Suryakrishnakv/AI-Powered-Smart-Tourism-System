from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


PREFERENCE_CATEGORY_CHOICES = [
    ('hill-stations', 'Hill Stations'),
    ('beaches', 'Beaches'),
    ('waterfalls', 'Waterfalls'),
    ('backwaters', 'Backwaters'),
    ('wildlife-forests', 'Wildlife and Forests'),
    ('adventure-tourism', 'Adventure Tourism'),
    ('historical-places', 'Historical Places'),
    ('cultural-heritage', 'Cultural and Heritage Sites'),
    ('religious-spiritual', 'Religious and Spiritual Places'),
    ('nature-photography', 'Nature and Photography'),
    ('eco-tourism', 'Eco-Tourism'),
    ('village-tourism', 'Village Tourism'),
]

MONTH_CHOICES = [
    (0, 'Any / Flexible Month'),
    (1, 'January'),
    (2, 'February'),
    (3, 'March'),
    (4, 'April'),
    (5, 'May'),
    (6, 'June'),
    (7, 'July'),
    (8, 'August'),
    (9, 'September'),
    (10, 'October'),
    (11, 'November'),
    (12, 'December'),
]


class TouristPreference(models.Model):
    """
    Stores personalized Kerala travel interests, constraints, and accessibility preferences
    for a registered tourist without collecting unnecessary personal information.
    """
    class BudgetTier(models.TextChoices):
        BELOW_2000 = 'BELOW_2000', 'Below ₹2,000'
        B_2000_5000 = '2000_5000', '₹2,000 – ₹5,000'
        B_5000_10000 = '5000_10000', '₹5,000 – ₹10,000'
        B_10000_20000 = '10000_20000', '₹10,000 – ₹20,000'
        ABOVE_20000 = 'ABOVE_20000', 'Above ₹20,000'
        CUSTOM = 'CUSTOM', 'Custom Budget'

    class DurationTier(models.TextChoices):
        ONE_DAY = '1_DAY', 'One Day'
        TWO_DAYS = '2_DAYS', 'Two Days'
        THREE_DAYS = '3_DAYS', 'Three Days'
        FOUR_FIVE_DAYS = '4_5_DAYS', 'Four to Five Days'
        SIX_SEVEN_DAYS = '6_7_DAYS', 'Six to Seven Days'
        CUSTOM = 'CUSTOM', 'Custom Duration'

    class StartLocationMode(models.TextChoices):
        GPS = 'GPS', 'GPS Current Location'
        MANUAL = 'MANUAL', 'Manually Entered Location'
        HUB = 'HUB', 'Selected Airport / Railway / Bus Hub'

    class DistancePreference(models.TextChoices):
        NEARBY = 'NEARBY', 'Nearby Destinations (≤ 25 km)'
        WITHIN_50 = 'WITHIN_50', 'Within 50 km'
        WITHIN_100 = 'WITHIN_100', 'Within 100 km'
        WITHIN_200 = 'WITHIN_200', 'Within 200 km'
        ANY = 'ANY', 'Any Distance Across Kerala'

    class TravelType(models.TextChoices):
        SOLO = 'SOLO', 'Solo Traveller'
        COUPLE = 'COUPLE', 'Couple'
        FAMILY = 'FAMILY', 'Family'
        FRIENDS = 'FRIENDS', 'Friends'
        SENIOR = 'SENIOR', 'Senior Citizens'

    class SeasonChoice(models.TextChoices):
        ANY = 'ANY', 'Any Season'
        WINTER = 'WINTER', 'Peak Cool Season (Oct – Feb)'
        SUMMER = 'SUMMER', 'Hill & Mist Season (Mar – May)'
        MONSOON = 'MONSOON', 'Green Monsoon (Jun – Aug)'
        POST_MONSOON = 'POST_MONSOON', 'Post-Monsoon (Sep – Nov)'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ai_preference',
    )
    preferred_categories = models.JSONField(default=list, blank=True)
    budget_tier = models.CharField(
        max_length=20,
        choices=BudgetTier.choices,
        default=BudgetTier.B_5000_10000,
    )
    custom_budget = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    duration_tier = models.CharField(
        max_length=20,
        choices=DurationTier.choices,
        default=DurationTier.TWO_DAYS,
    )
    custom_duration_days = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
    )
    starting_location_mode = models.CharField(
        max_length=15,
        choices=StartLocationMode.choices,
        default=StartLocationMode.MANUAL,
    )
    starting_location_name = models.CharField(max_length=200, blank=True, default='Kochi (Ernakulam)')
    starting_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    starting_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    starting_hub = models.ForeignKey(
        'destinations.TransportHub',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tourist_preferences',
    )
    distance_preference = models.CharField(
        max_length=20,
        choices=DistancePreference.choices,
        default=DistancePreference.WITHIN_100,
    )
    travel_type = models.CharField(
        max_length=15,
        choices=TravelType.choices,
        default=TravelType.FAMILY,
    )
    preferred_season = models.CharField(
        max_length=20,
        choices=SeasonChoice.choices,
        default=SeasonChoice.ANY,
    )
    preferred_month = models.PositiveSmallIntegerField(
        choices=MONTH_CHOICES,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(12)],
    )
    wheelchair_accessible = models.BooleanField(default=False)
    easy_walking = models.BooleanField(default=False)
    senior_friendly = models.BooleanField(default=False)
    family_friendly = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tourist AI Preference'
        verbose_name_plural = 'Tourist AI Preferences'

    def clean(self):
        super().clean()
        if self.custom_budget is not None and self.custom_budget < 0:
            raise ValidationError({'custom_budget': 'Budget cannot be negative.'})
        if self.custom_duration_days is not None and self.custom_duration_days < 1:
            raise ValidationError({'custom_duration_days': 'Travel duration must be at least 1 day.'})

    @property
    def effective_budget_inr(self):
        mapping = {
            self.BudgetTier.BELOW_2000: Decimal('2000.00'),
            self.BudgetTier.B_2000_5000: Decimal('5000.00'),
            self.BudgetTier.B_5000_10000: Decimal('10000.00'),
            self.BudgetTier.B_10000_20000: Decimal('20000.00'),
            self.BudgetTier.ABOVE_20000: Decimal('35000.00'),
        }
        if self.budget_tier == self.BudgetTier.CUSTOM and self.custom_budget is not None:
            return self.custom_budget
        return mapping.get(self.budget_tier, Decimal('10000.00'))

    @property
    def effective_duration_days(self):
        mapping = {
            self.DurationTier.ONE_DAY: 1,
            self.DurationTier.TWO_DAYS: 2,
            self.DurationTier.THREE_DAYS: 3,
            self.DurationTier.FOUR_FIVE_DAYS: 5,
            self.DurationTier.SIX_SEVEN_DAYS: 7,
        }
        if self.duration_tier == self.DurationTier.CUSTOM and self.custom_duration_days:
            return int(self.custom_duration_days)
        return mapping.get(self.duration_tier, 2)

    @property
    def effective_max_distance_km(self):
        mapping = {
            self.DistancePreference.NEARBY: 25.0,
            self.DistancePreference.WITHIN_50: 50.0,
            self.DistancePreference.WITHIN_100: 100.0,
            self.DistancePreference.WITHIN_200: 200.0,
            self.DistancePreference.ANY: None,
        }
        return mapping.get(self.distance_preference)

    def __str__(self):
        return f"Preferences: {self.user.username} ({self.get_travel_type_display()})"


class RecommendationConfig(models.Model):
    """
    Admin-configurable weights for deterministic hybrid recommendation ranking.
    """
    name = models.CharField(max_length=100, default='Default Kerala Hybrid Scorer', unique=True)
    is_active = models.BooleanField(default=True)
    weight_interest = models.FloatField(default=30.0)
    weight_category = models.FloatField(default=15.0)
    weight_distance = models.FloatField(default=20.0)
    weight_budget = models.FloatField(default=10.0)
    weight_season = models.FloatField(default=10.0)
    weight_accessibility = models.FloatField(default=8.0)
    weight_rating = models.FloatField(default=4.0)
    weight_feedback = models.FloatField(default=3.0)
    hidden_gem_max_reviews = models.PositiveIntegerField(default=2)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Recommendation Ranking Config'
        verbose_name_plural = 'Recommendation Ranking Configs'

    @classmethod
    def get_active(cls):
        cfg = cls.objects.filter(is_active=True).order_by('-updated_at').first()
        if cfg is None:
            cfg, _ = cls.objects.get_or_create(name='Default Kerala Hybrid Scorer')
        return cfg

    def __str__(self):
        return f"{self.name} ({'Active' if self.is_active else 'Inactive'})"


class RecommendationHistory(models.Model):
    """
    Persisted audit/activity record of recommended destinations with full score breakdown.
    """
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='recommendation_history')
    destination = models.ForeignKey('destinations.Destination', on_delete=models.CASCADE, related_name='recommendation_logs')
    score = models.FloatField(default=0.0)
    score_breakdown_json = models.JSONField(default=dict, blank=True)
    reason_text = models.CharField(max_length=255, blank=True)
    section_tag = models.CharField(max_length=50, default='top_picks')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-score']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['section_tag', '-score']),
        ]
        verbose_name = 'Recommendation History Entry'
        verbose_name_plural = 'Recommendation History Entries'


class TouristFeedback(models.Model):
    """
    Private per-tourist feedback on recommendations.
    Strictly separated from public ratings (DestinationReview) and admin verification status.
    """
    class FeedbackType(models.TextChoices):
        INTERESTED = 'INTERESTED', 'Interested'
        NOT_INTERESTED = 'NOT_INTERESTED', 'Not Interested'
        ALREADY_VISITED = 'ALREADY_VISITED', 'Already Visited'
        VISITED = 'VISITED', 'Visited Destination'
        NOT_RELEVANT = 'NOT_RELEVANT', 'Not Relevant'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='recommendation_feedback')
    destination = models.ForeignKey('destinations.Destination', on_delete=models.CASCADE, related_name='tourist_feedback')
    feedback_type = models.CharField(max_length=25, choices=FeedbackType.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'destination', 'feedback_type')
        indexes = [
            models.Index(fields=['user', 'feedback_type']),
            models.Index(fields=['destination', 'feedback_type']),
        ]
        verbose_name = 'Tourist Recommendation Feedback'
        verbose_name_plural = 'Tourist Recommendation Feedback'

    def __str__(self):
        return f"{self.user.username}: {self.destination.name} ({self.feedback_type})"


class ChatSession(models.Model):
    """
    Scoped conversational thread for the Kerala Smart Travel Assistant.
    Authenticated users only access their own sessions; public portal users are scoped by session_key.
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='ai_chat_sessions',
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    title = models.CharField(max_length=200, default='Kerala Travel Conversation')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['user', '-updated_at']),
        ]

    def __str__(self):
        owner = self.user.username if self.user_id else f"anon:{self.session_key[:8]}"
        return f"{self.title} ({owner})"


class ChatMessage(models.Model):
    """
    Single message inside a ChatSession recording retrieved DB provenance.
    """
    class SenderRole(models.TextChoices):
        USER = 'USER', 'Tourist'
        ASSISTANT = 'ASSISTANT', 'Kerala Smart Travel Assistant'

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=15, choices=SenderRole.choices)
    message = models.TextField()
    retrieved_destination_ids = models.JSONField(default=list, blank=True)
    provider_used = models.CharField(max_length=40, default='grounded_db')
    is_grounded = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']
        indexes = [
            models.Index(fields=['session', 'created_at']),
        ]
