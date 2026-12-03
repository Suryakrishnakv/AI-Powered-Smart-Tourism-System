import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from core.models import VerificationStatus
from destinations.models import Destination
from passport.models import PassportProfileSetting
from passport.services import (
    get_national_leaderboard,
    get_user_passport_summary,
    record_destination_stamp,
)


@login_required(login_url='accounts:login')
def passport_dashboard_view(request):
    """All-India Digital Tourism Passport showing visited States, UTs, Districts, Stamps & Badges."""
    pref, _ = PassportProfileSetting.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action == 'checkin':
            dest_id = request.POST.get('destination_id', '').strip()
            if not dest_id.isdigit():
                messages.error(request, 'Select a valid verified destination.')
                return redirect('passport:dashboard')
            dest = get_object_or_404(Destination, id=int(dest_id))
            lat = request.POST.get('latitude', '').strip() or None
            lng = request.POST.get('longitude', '').strip() or None
            note = request.POST.get('visit_note', '').strip()
            stamp, created = record_destination_stamp(request.user, dest, lat=lat, lng=lng, visit_note=note)
            if created:
                messages.success(request, f'Digital Stamp collected for {dest.name} ({stamp.get_verification_mode_display()}, +{stamp.points_earned} pts)!')
            else:
                messages.info(request, f'You already hold stamp {stamp.stamp_code} for {dest.name}.')
            return redirect('passport:dashboard')
        if action == 'privacy':
            pref.show_on_leaderboard = request.POST.get('show_on_leaderboard') == 'on'
            pref.public_alias = request.POST.get('public_alias', '').strip()[:80]
            pref.save()
            messages.success(request, 'Passport leaderboard visibility settings updated.')
            return redirect('passport:dashboard')

    summary = get_user_passport_summary(request.user)
    checkin_candidates = Destination.objects.filter(
        verification_status__in=[VerificationStatus.VERIFIED, VerificationStatus.LIVE]
    ).select_related('state', 'district').order_by('state__name', 'name')[:150]

    return render(request, 'passport/passport_dashboard.html', {
        'summary': summary,
        'pref': pref,
        'checkin_candidates': checkin_candidates,
    })


@require_GET
def passport_leaderboard_view(request):
    """Public privacy-safe National Tourism Passport Leaderboard."""
    rows = get_national_leaderboard(limit=25)
    return render(request, 'passport/leaderboard.html', {'leaderboard': rows})


@require_POST
def api_passport_checkin(request):
    """JSON endpoint to stamp a destination with optional browser GPS proximity check."""
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
    try:
        payload = json.loads(request.body.decode('utf-8'))
        dest_id = int(payload.get('destination_id'))
    except Exception:
        return JsonResponse({'status': 'error', 'message': 'Valid destination_id required.'}, status=400)

    dest = get_object_or_404(Destination, id=dest_id)
    stamp, created = record_destination_stamp(
        request.user,
        dest,
        lat=payload.get('latitude'),
        lng=payload.get('longitude'),
        visit_note=payload.get('visit_note', ''),
    )
    return JsonResponse({
        'status': 'success',
        'created': created,
        'stamp_code': stamp.stamp_code,
        'verification_mode': stamp.verification_mode,
        'points_earned': stamp.points_earned,
    })
