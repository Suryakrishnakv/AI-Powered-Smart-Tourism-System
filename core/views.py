from django.shortcuts import render
from django.db.models import Count
from destinations.models import Category, Destination, District


def home(request):
    """Landing homepage for Kerala Smart Tourism System."""
    district_names = [
        "Thiruvananthapuram", "Kollam", "Pathanamthitta", "Alappuzha",
        "Kottayam", "Idukki", "Ernakulam", "Thrissur", "Palakkad",
        "Malappuram", "Kozhikode", "Wayanad", "Kannur", "Kasaragod"
    ]
    active_districts = {
        d.name: {"slug": d.slug, "count": d.dest_count}
        for d in District.objects.annotate(dest_count=Count("destinations"))
        if d.dest_count > 0
    }
    districts = [
        {
            "name": name,
            "slug": active_districts[name]["slug"] if name in active_districts else None,
            "count": active_districts[name]["count"] if name in active_districts else 0,
        }
        for name in district_names
    ]

    db_categories = list(
        Category.objects.annotate(dest_count=Count("destinations")).order_by("id")
    )
    if db_categories:
        categories = [
            {
                "name": c.name,
                "slug": c.slug,
                "icon": c.icon or "bi-geo-alt",
                "desc": c.description,
                "count": c.dest_count,
            }
            for c in db_categories
        ]
    else:
        categories = [
            {"name": "Hill Stations and Nature", "slug": "hill-stations-and-nature", "icon": "bi-tree-fill", "desc": "Misty peaks & tea gardens of Munnar & Wayanad", "count": 0},
            {"name": "Beaches and Coastal Attractions", "slug": "beaches-and-coastal", "icon": "bi-umbrella", "desc": "Golden shores of Kovalam, Varkala & Kollam", "count": 0},
            {"name": "Dams, Lakes and Backwaters", "slug": "dams-lakes-and-backwaters", "icon": "bi-water", "desc": "Serene houseboat trails in Ashtamudi & Alappuzha", "count": 0},
            {"name": "Waterfalls", "slug": "waterfalls", "icon": "bi-droplet-fill", "desc": "Cascades of Athirappilly, Meenmutty & Palaruvi", "count": 0},
            {"name": "Wildlife and Ecotourism", "slug": "wildlife-and-ecotourism", "icon": "bi-binoculars-fill", "desc": "Periyar, Shendurney & Wayanad reserves", "count": 0},
            {"name": "Historical Places and Museums", "slug": "historical-places-and-museums", "icon": "bi-bank", "desc": "Fort Kochi, Punalur Bridge & royal palaces", "count": 0},
        ]

    return render(request, 'home.html', {
        'districts': districts,
        'categories': categories,
        'total_destinations': Destination.objects.count(),
        'active_districts_count': len(active_districts),
    })


def about(request):
    """About Kerala Smart Tourism."""
    return render(request, 'about.html')
