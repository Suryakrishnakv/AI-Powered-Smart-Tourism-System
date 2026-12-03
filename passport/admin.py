from django.contrib import admin
from .models import PassportBadge, PassportProfileSetting, TouristStamp, UserPassportBadge


@admin.register(TouristStamp)
class TouristStampAdmin(admin.ModelAdmin):
    list_display = ('user', 'destination', 'state', 'district', 'verification_mode', 'points_earned', 'stamped_at')
    list_filter = ('verification_mode', 'state')
    search_fields = ('user__username', 'destination__name', 'stamp_code')


@admin.register(PassportBadge)
class PassportBadgeAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'points_bonus')


@admin.register(UserPassportBadge)
class UserPassportBadgeAdmin(admin.ModelAdmin):
    list_display = ('user', 'badge', 'earned_at')


@admin.register(PassportProfileSetting)
class PassportProfileSettingAdmin(admin.ModelAdmin):
    list_display = ('user', 'show_on_leaderboard', 'public_alias')
