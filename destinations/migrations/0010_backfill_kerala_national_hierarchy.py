from decimal import Decimal
from django.db import migrations


def backfill_kerala_hierarchy(apps, schema_editor):
    Country = apps.get_model('destinations', 'Country')
    StateOrUT = apps.get_model('destinations', 'StateOrUT')
    District = apps.get_model('destinations', 'District')
    Destination = apps.get_model('destinations', 'Destination')
    TransportHub = apps.get_model('destinations', 'TransportHub')
    Accommodation = apps.get_model('accommodations', 'Accommodation')
    EmergencyService = apps.get_model('safety', 'EmergencyService')
    FestivalEvent = apps.get_model('safety', 'FestivalEvent')
    TravelAlert = apps.get_model('safety', 'TravelAlert')
    TouristProfile = apps.get_model('accounts', 'TouristProfile')

    india, _ = Country.objects.get_or_create(
        iso_code='IN',
        defaults={
            'name': 'India',
            'slug': 'india',
            'iso3_code': 'IND',
            'capital': 'New Delhi',
            'source_name': 'Government of India Official Portal',
            'source_url': 'https://www.india.gov.in/',
            'verification_status': 'VERIFIED',
        },
    )

    kerala, _ = StateOrUT.objects.get_or_create(
        code='KL',
        defaults={
            'country': india,
            'name': 'Kerala',
            'slug': 'kerala',
            'region_type': 'STATE',
            'capital': 'Thiruvananthapuram',
            'latitude': Decimal('10.850516'),
            'longitude': Decimal('76.271080'),
            'official_tourism_website': 'https://www.keralatourism.org/',
            'tourism_helpline': '1800-425-4747',
            'description': 'Gods Own Country — South India coastal, backwater, hill station, and heritage tourism state.',
            'source_name': 'Department of Tourism, Government of Kerala',
            'source_url': 'https://www.keralatourism.org/',
            'verification_status': 'VERIFIED',
        },
    )

    # Backfill existing Kerala districts & child entities cleanly without changing any IDs or slugs
    District.objects.filter(state__isnull=True).update(state=kerala)
    kerala_district_ids = list(District.objects.filter(state=kerala).values_list('id', flat=True))
    if kerala_district_ids:
        Destination.objects.filter(district_id__in=kerala_district_ids, state__isnull=True).update(
            state=kerala, country=india
        )
        Destination.objects.filter(country__isnull=True).update(country=india)
        TransportHub.objects.filter(district_id__in=kerala_district_ids, state__isnull=True).update(state=kerala)
        Accommodation.objects.filter(district_id__in=kerala_district_ids, state__isnull=True).update(state=kerala)
        EmergencyService.objects.filter(district_id__in=kerala_district_ids, state__isnull=True).update(state=kerala)
        FestivalEvent.objects.filter(district_id__in=kerala_district_ids, state__isnull=True).update(state=kerala)
        TravelAlert.objects.filter(affected_district_id__in=kerala_district_ids, affected_state__isnull=True).update(
            affected_state=kerala
        )

    TouristProfile.objects.filter(home_state__isnull=True).exclude(district='').update(home_state=kerala)


def reverse_backfill(apps, schema_editor):
    # Safe non-destructive reverse migration: preserves all Kerala districts, destinations, and user data
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('destinations', '0009_alter_district_options_alter_district_dtpc_contact_and_more'),
        ('accommodations', '0002_accommodation_city_accommodation_state'),
        ('safety', '0002_emergencyservice_state_festivalevent_state_and_more'),
        ('accounts', '0003_touristprofile_home_state_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_kerala_hierarchy, reverse_backfill),
    ]
