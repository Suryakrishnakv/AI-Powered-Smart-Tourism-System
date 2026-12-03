from django.db import models
from django.contrib.auth.models import User

class TouristProfile(models.Model):
    """
    Profile model for tourists visiting Kerala, linked 1-to-1 with Django's User model.
    """
    DISTRICT_CHOICES = [
        ('Thiruvananthapuram', 'Thiruvananthapuram'),
        ('Kollam', 'Kollam'),
        ('Pathanamthitta', 'Pathanamthitta'),
        ('Alappuzha', 'Alappuzha'),
        ('Kottayam', 'Kottayam'),
        ('Idukki', 'Idukki'),
        ('Ernakulam', 'Ernakulam'),
        ('Thrissur', 'Thrissur'),
        ('Palakkad', 'Palakkad'),
        ('Malappuram', 'Malappuram'),
        ('Kozhikode', 'Kozhikode'),
        ('Wayanad', 'Wayanad'),
        ('Kannur', 'Kannur'),
        ('Kasaragod', 'Kasaragod'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='tourist_profile'
    )
    phone_number = models.CharField(max_length=20, blank=True, verbose_name="Phone Number")
    profile_image = models.ImageField(upload_to='profiles/', blank=True, null=True, verbose_name="Profile Image")
    address = models.TextField(blank=True, verbose_name="Address")
    home_state = models.ForeignKey(
        'destinations.StateOrUT', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='resident_profiles', verbose_name="Home / Preferred State or UT"
    )
    district = models.CharField(max_length=100, blank=True, verbose_name="Preferred/Home District")
    
    # GPS Location and Interactive Map Coordinates
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, verbose_name="GPS Latitude")
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True, verbose_name="GPS Longitude")
    location_address = models.CharField(max_length=255, blank=True, verbose_name="GPS Location / Landmark")

    created_date = models.DateTimeField(auto_now_add=True, verbose_name="Created Date")

    class Meta:
        verbose_name = "Tourist Profile"
        verbose_name_plural = "Tourist Profiles"
        ordering = ['-created_date']

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.phone_number or 'No phone'})"


class AdminRoleScope(models.Model):
    """
    Role-Based Access Control (RBAC) scope for Super Admin, State Admin, and District Admin.
    Tourists without an AdminRoleScope and without is_staff never access admin modules.
    """
    class RoleLevel(models.TextChoices):
        SUPER_ADMIN = 'SUPER_ADMIN', 'Super Admin (All India)'
        STATE_ADMIN = 'STATE_ADMIN', 'State / UT Admin'
        DISTRICT_ADMIN = 'DISTRICT_ADMIN', 'District Admin'

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='admin_scope')
    role_level = models.CharField(max_length=20, choices=RoleLevel.choices, default=RoleLevel.SUPER_ADMIN)
    assigned_state = models.ForeignKey(
        'destinations.StateOrUT', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='scoped_admins'
    )
    assigned_district = models.ForeignKey(
        'destinations.District', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='scoped_admins'
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Admin Role Scope'
        verbose_name_plural = 'Admin Role Scopes'

    def __str__(self):
        return f"{self.user.username} ({self.get_role_level_display()})"
