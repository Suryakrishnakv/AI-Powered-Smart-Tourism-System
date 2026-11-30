import urllib.parse

from django.core.management.base import BaseCommand
from django.db import transaction

from destinations.models import Destination, DestinationImage

# Each tuple:
# (district_slug, destination_slug, commons_file_title, image_url, caption, artist, license_name)
VERIFIED_DESTINATION_IMAGES = [
    (
        'pathanamthitta',
        'malikappuram-devi-temple',
        'File:Sabarimala 5.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/4/4c/Sabarimala_5.jpg/1280px-Sabarimala_5.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Sabarimala Sannidhanam Complex & Malikappuram Precinct',
        'Dhinakar01',
        'CC BY-SA 4.0',
    ),
    (
        'thrissur',
        'vaidyaratnam-ayurveda-museum',
        'File:Herbal Garden.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c0/Herbal_Garden.jpg/1280px-Herbal_Garden.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Vaidyaratnam Oushadhasala Medicinal Herbal Garden, Ollur',
        'Tachs',
        'CC BY-SA 4.0',
    ),
    (
        'malappuram',
        'arya-vaidya-sala-herbal-garden-kottakkal',
        'File:Kottakkal Arya Vaidya Sala.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c0/Kottakkal_Arya_Vaidya_Sala.jpg/1280px-Kottakkal_Arya_Vaidya_Sala.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kottakkal Arya Vaidya Sala Campus & Herbal Precinct',
        'aryavaidyasala.com',
        'CC BY-SA 4.0',
    ),
    (
        'kozhikode',
        'elathur-beach-korapuzha',
        'File:Elathur 2.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/3/34/Elathur_2.jpg/1280px-Elathur_2.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Elathur & Korapuzha Coastal Vicinity, Kozhikode',
        'Prof tpms',
        'CC BY-SA 4.0',
    ),
    (
        'wayanad',
        'banasura-hill',
        'File:Banasura Hill 1.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/8/89/Banasura_Hill_1.jpg/1280px-Banasura_Hill_1.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Banasura Hill Peak & Ridge Landscape, Wayanad',
        'Abhijith VG',
        'CC BY-SA 4.0',
    ),
    (
        'wayanad',
        'aranamala-meppadi',
        'File:Aranamala.png',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fb/Aranamala.png/1280px-Aranamala.png?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Aranamala Foothills & Peak View, Meppadi, Wayanad',
        'Shagin sunny',
        'CC BY-SA 4.0',
    ),
    (
        'wayanad',
        '900-kandi-glass-bridge',
        'File:View from 900 kandi IMG20260126154406.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/d/d6/View_from_900_kandi_IMG20260126154406.jpg/1280px-View_from_900_kandi_IMG20260126154406.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        '900 Kandi Forest Canopy & Valley Viewpoint, Wayanad',
        'SijiR',
        'CC BY-SA 4.0',
    ),
    (
        'wayanad',
        'priyadarshini-tea-environs',
        'File:Boystown, Mananthavady tea gardens virboythse2k22 (25).jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/d/d5/Boystown%2C_Mananthavady_tea_gardens_virboythse2k22_%2825%29.jpg/1280px-Boystown%2C_Mananthavady_tea_gardens_virboythse2k22_%2825%29.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Highland Tea Estates along Pancharakolly-Boys Town Ridge, Mananthavady',
        'Vinayaraj',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'ettikulam-beach',
        'File:Ezhimala beach.JPG',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/1/1a/Ezhimala_beach.JPG/1280px-Ezhimala_beach.JPG?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Ettikulam Beach & Ezhimala Coastal Headland, Kannur',
        'Sreejithk2000',
        'CC BY-SA 3.0',
    ),
    (
        'kannur',
        'chal-beach',
        'File:Azhikkal beach Kannur.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c9/Azhikkal_beach_Kannur.jpg/1280px-Azhikkal_beach_Kannur.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Azhikode-Azhikkal Coastal Stretch, Kannur',
        'Afsarnayakkan',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'kunnathur-padi',
        'File:Kunnathoor Padi Muthappan Temple Gate.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/d/d2/Kunnathoor_Padi_Muthappan_Temple_Gate.jpg/1280px-Kunnathoor_Padi_Muthappan_Temple_Gate.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kunnathur Padi Sree Muthappan Temple Entrance, Kannur',
        'Vijayakumarblathur',
        'CC BY-SA 3.0',
    ),
    (
        'kannur',
        'alakapuri-waterfalls-kanjirakolly',
        'File:Alakapuri waterfall.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/72/Alakapuri_waterfall.jpg/1280px-Alakapuri_waterfall.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Alakapuri Waterfalls at Kanjirakolly, Kannur',
        'Charan Kumar',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'kattampally-wetlands',
        'File:Kattampally 2026 Nov 005.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/8/88/Kattampally_2026_Nov_005.jpg/1280px-Kattampally_2026_Nov_005.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kattampally Wetlands & Birdwatching Habitat, Kannur',
        'Manojk',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'gundert-bungalow-thalassery',
        'File:Hermann Gundert bungalow.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5f/Hermann_Gundert_bungalow.jpg/1280px-Hermann_Gundert_bungalow.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Hermann Gundert Heritage Bungalow, Illikkunnu, Thalassery',
        'Jameela P.',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'kannur-lighthouse',
        'File:Kannur Lighthouse.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/6/6b/Kannur_Lighthouse.jpg/1280px-Kannur_Lighthouse.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kannur Lighthouse near Payyambalam Coast',
        'Sarin Vinod',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'thalassery-lighthouse',
        'File:Thalassery Light House, Kannur.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/e/ef/Thalassery_Light_House%2C_Kannur.jpg/1280px-Thalassery_Light_House%2C_Kannur.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Thalassery Lighthouse Coastal Tower, Kannur',
        'Vipin Wilfred',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'madayi-fort',
        'File:Madayi kotta.JPG',
        'https://upload.wikimedia.org/wikipedia/commons/7/7e/Madayi_kotta.JPG?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail_unscaled',
        'Madayi Fort Historic Laterite Ruins (Pazhi Kotta)',
        'Bijesh',
        'CC BY-SA 3.0',
    ),
    (
        'kannur',
        'odam-handloom-museum-kannur',
        'File:Handloom Museum, Payyambalam, Kannur (69).jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/5/50/Handloom_Museum%2C_Payyambalam%2C_Kannur_%2869%29.jpg/1280px-Handloom_Museum%2C_Payyambalam%2C_Kannur_%2869%29.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'HANVEEV Odam Handloom Museum, Payyambalam, Kannur',
        'Vinayaraj',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'madayi-kavu-temple',
        'File:Madayi Kavu.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/6/64/Madayi_Kavu.jpg/1280px-Madayi_Kavu.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Madayi Kavu (Thiruvarkadu Bhagavathy Temple), Kannur',
        'Ram K Bhattatirippad',
        'CC BY-SA 3.0',
    ),
    (
        'kannur',
        'sree-ramaswami-temple-thiruvangad',
        'File:ThiruvangadTempleFrontView 2832.JPG',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/90/ThiruvangadTempleFrontView_2832.JPG/1280px-ThiruvangadTempleFrontView_2832.JPG?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Thiruvangad Sree Ramaswami Temple Front View, Thalassery',
        'Primejyothi',
        'CC BY-SA 3.0',
    ),
    (
        'kannur',
        'holy-trinity-cathedral-kannur',
        'File:Holy trinity Cathedral Kannur 2020.jpg',
        'https://upload.wikimedia.org/wikipedia/commons/9/9c/Holy_trinity_Cathedral_Kannur_2020.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail_unscaled',
        'Holy Trinity Cathedral Facade, Burnassery, Kannur',
        'Xakimoy547',
        'CC BY 4.0',
    ),
    (
        'kannur',
        'kerala-folklore-academy-chirakkal',
        'File:Folklore Academy and Museum at Chirakkal kannur uploads by Vijayanrajapuram 03.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/2/23/Folklore_Academy_and_Museum_at_Chirakkal_kannur_uploads_by_Vijayanrajapuram_03.jpg/1280px-Folklore_Academy_and_Museum_at_Chirakkal_kannur_uploads_by_Vijayanrajapuram_03.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kerala Folklore Academy & Museum at Chirakkal Palace, Kannur',
        'Vijayanrajapuram',
        'CC BY-SA 4.0',
    ),
    (
        'kannur',
        'vismaya-water-theme-park',
        'File:Vismaya water theam park parassinikadavu.JPG',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/2/2a/Vismaya_water_theam_park_parassinikadavu.JPG/1280px-Vismaya_water_theam_park_parassinikadavu.JPG?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Vismaya Water Theme Park, Parassinikadavu, Kannur',
        'Vijayakumarblathur',
        'CC BY-SA 3.0',
    ),
    (
        'kannur',
        'sea-view-park-thalassery',
        'File:Thalassery Beach, Kannur District (2).jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/77/Thalassery_Beach%2C_Kannur_District_%282%29.jpg/1280px-Thalassery_Beach%2C_Kannur_District_%282%29.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Thalassery Sea View Coastline near Centenary Park',
        'Prof tpms',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'bekal-beach-park',
        'File:Beach Park-2.jpg',
        'https://upload.wikimedia.org/wikipedia/commons/3/34/Beach_Park-2.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail_unscaled',
        'Bekal Beach Park & Pallikere Coastline, Kasaragod',
        'Zakirr',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'kappil-beach-kasaragod',
        'File:Traditional boat of kerala.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/3/3c/Traditional_boat_of_kerala.jpg/1280px-Traditional_boat_of_kerala.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Bekal Coastline Shoreline & Traditional Fishing Boat, Kasaragod',
        'Vinay Robin Antony',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'kanwatheertha-beach',
        'File:Beach Beauty.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/6/67/Beach_Beauty.jpg/1280px-Beach_Beauty.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Manjeshwar Coastline & Harbour Shore near Kanwatheertha Beach',
        'Shara9368',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'thaikadappuram-beach',
        'File:Neithal leisure park 1.jpg',
        'https://upload.wikimedia.org/wikipedia/commons/7/77/Neithal_leisure_park_1.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail_unscaled',
        'Thaikadappuram Coast & Neithal Leisure Park, Nileshwar',
        'Abhilash raman',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'kanhangad-hosdurg-beach',
        'File:Kanhangad, Kerala, India. (4804997740).jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/b/bf/Kanhangad%2C_Kerala%2C_India._%284804997740%29.jpg/1280px-Kanhangad%2C_Kerala%2C_India._%284804997740%29.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kanhangad Beach Road Coastal Stretch, Kasaragod',
        'Shareef Taliparamba',
        'CC BY-SA 2.0',
    ),
    (
        'kasaragod',
        'chithari-beach',
        'File:Chithari Estuary BirdWalk 2026 DSCN4944.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/0/03/Chithari_Estuary_BirdWalk_2026_DSCN4944.jpg/1280px-Chithari_Estuary_BirdWalk_2026_DSCN4944.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Chithari Estuary & Coastal Wetlands, Kasaragod',
        'Manojk',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'padanna-beach',
        'File:Photos taken from a boat ride along the Kavvayi backwaters, Payyannur, Kannur (100).jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/9/94/Photos_taken_from_a_boat_ride_along_the_Kavvayi_backwaters%2C_Payyannur%2C_Kannur_%28100%29.jpg/1280px-Photos_taken_from_a_boat_ride_along_the_Kavvayi_backwaters%2C_Payyannur%2C_Kannur_%28100%29.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Padanna-Kavvayi Coastal Backwater Islands',
        'Vinayaraj',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'maipady-palace',
        'File:Maipady palace.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/e/e6/Maipady_palace.jpg/1280px-Maipady_palace.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Maipady Palace Heritage Residence, Kasaragod',
        'Anilpm',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'kottancheri-hills',
        'File:Kottancheri forest.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/7/71/Kottancheri_forest.jpg/1280px-Kottancheri_forest.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kottancheri Hills Rainforest Canopy, Kasaragod',
        'Nativeplants garden',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'kottappuram-backwaters-nileshwar',
        'File:Kottappuram-nileshwaram-house-boat.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a7/Kottappuram-nileshwaram-house-boat.jpg/1280px-Kottappuram-nileshwaram-house-boat.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kottappuram Backwaters & Houseboat Cruise, Nileshwar',
        'Rajeshodayanchal',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'chandragiri-boat-cruise',
        'File:Chandragiri River.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b9/Chandragiri_River.jpg/1280px-Chandragiri_River.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Chandragiri River Scenic Stretch, Kasaragod',
        'Anikatipalla',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'kammadam-sacred-grove',
        'File:കമ്മാടം കാവ്- Kammadam Kaavu.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/4/4a/%E0%B4%95%E0%B4%AE%E0%B5%8D%E0%B4%AE%E0%B4%BE%E0%B4%9F%E0%B4%82_%E0%B4%95%E0%B4%BE%E0%B4%B5%E0%B5%8D-_Kammadam_Kaavu.jpg/1280px-%E0%B4%95%E0%B4%AE%E0%B5%8D%E0%B4%AE%E0%B4%BE%E0%B4%9F%E0%B4%82_%E0%B4%95%E0%B4%BE%E0%B4%B5%E0%B5%8D-_Kammadam_Kaavu.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kammadam Sacred Grove (Kammadam Kavu), Bheemanady',
        'Deepa Chandran2014',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'theruvath-mosque-kasaragod',
        'File:Hydrose Juma Masjid Theruvath Thalangara.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/5/55/Hydrose_Juma_Masjid_Theruvath_Thalangara.jpg/1280px-Hydrose_Juma_Masjid_Theruvath_Thalangara.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Hydrose Juma Masjid, Theruvath-Thalangara, Kasaragod',
        'Prof tpms',
        'CC0',
    ),
    (
        'kasaragod',
        'nellikunnu-mosque-kasaragod',
        'File:Nellikkunnu Mosque.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/2/29/Nellikkunnu_Mosque.jpg/1280px-Nellikkunnu_Mosque.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Nellikunnu Muhyaddin Juma Masjid (Thangal Uppappa Mosque)',
        'Prof tpms',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'manjeshwar-jain-temple',
        'File:Manjeshwar Jain Temple.JPG',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/c/cd/Manjeshwar_Jain_Temple.JPG/1280px-Manjeshwar_Jain_Temple.JPG?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Manjeshwar Chaturmukha Jain Temple Heritage Facade',
        'Noeljoe85',
        'CC BY-SA 3.0',
    ),
    (
        'kasaragod',
        'kanila-bhagavathi-temple',
        'File:Kanila shree bhagavathi temple.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b6/Kanila_shree_bhagavathi_temple.jpg/1280px-Kanila_shree_bhagavathi_temple.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Kanila Shree Bhagavathi Temple, Manjeshwar',
        'User:Vgandhi',
        'Public domain',
    ),
    (
        'kasaragod',
        'kasaragod-weavers-cooperative',
        'File:Saree of Kasaragod.jpg',
        'https://upload.wikimedia.org/wikipedia/commons/4/48/Saree_of_Kasaragod.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail_unscaled',
        'Authentic GI-Tagged Kasaragod Handloom Saree',
        'Malluchronicle',
        'CC BY-SA 4.0',
    ),
    (
        'kasaragod',
        'bekal-hole-aqua-park',
        'File:Bekal Ripples.jpg',
        'https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c5/Bekal_Ripples.jpg/1280px-Bekal_Ripples.jpg?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=thumbnail',
        'Backwater Boats & Waterfront near Bekal Aqua Park',
        'Karikkan',
        'CC BY-SA 4.0',
    ),
]


class Command(BaseCommand):
    """Idempotently populate verified Wikimedia Commons photographs on missing-image destinations."""

    help = (
        'Backfills verified, non-duplicate Wikimedia Commons images with captions '
        'and CC/Public Domain attributions for Kerala destinations lacking photos.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Overwrite existing main_image_url for matching slugs.',
        )

    def handle(self, *args, **options):
        force = options['force']
        updated_count = 0
        skipped_count = 0
        missing_count = 0

        with transaction.atomic():
            for dslug, slug, file_title, image_url, caption, artist, license_name in VERIFIED_DESTINATION_IMAGES:
                dest = Destination.objects.filter(district__slug=dslug, slug=slug).first()
                if not dest:
                    missing_count += 1
                    continue

                if (dest.main_image or dest.main_image_url) and not force:
                    skipped_count += 1
                    continue

                # Enforce strict non-duplication across all destination rows
                if Destination.objects.filter(main_image_url=image_url).exclude(pk=dest.pk).exists():
                    self.stdout.write(self.style.WARNING(f'Skipped duplicate URL for {dest.name}'))
                    skipped_count += 1
                    continue

                attribution = f'{artist} ({license_name}, Wikimedia Commons)'[:255]
                commons_page = 'https://commons.wikimedia.org/wiki/' + urllib.parse.quote(
                    file_title.replace(' ', '_'), safe=':/()'
                )

                dest.main_image_url = image_url
                dest.image_caption = caption[:255]
                dest.image_attribution = attribution
                dest.save(update_fields=['main_image_url', 'image_caption', 'image_attribution', 'updated_at'])

                DestinationImage.objects.get_or_create(
                    destination=dest,
                    image_url=image_url,
                    defaults={
                        'caption': caption[:255],
                        'source_name': 'Wikimedia Commons',
                        'source_url': commons_page[:500],
                        'license_info': license_name[:150],
                        'photographer_attribution': artist[:200],
                    },
                )
                updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Verified image backfill complete: updated={updated_count}, '
                f'skipped={skipped_count}, unmatched={missing_count}'
            )
        )
