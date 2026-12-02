import csv
import io
import zipfile
from xml.sax.saxutils import escape

from django.contrib.auth import get_user_model
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from accommodations.models import Accommodation
from analytics.services.data_quality import build_comprehensive_quality_center
from analytics.services.metrics import get_executive_dashboard_metrics
from destinations.models import Destination, SavedTrip, TransportHub

User = get_user_model()

REPORT_LABELS = {
    'tourism_summary': 'Kerala Tourism Summary Report',
    'district_wise': 'District-Wise Analytics Report (14 Districts)',
    'verification_status': 'Destination Verification Audit Report',
    'tourist_registrations': 'Sanitized Tourist Registration Summary Report',
    'trip_reports': 'Saved Trip Itinerary Activity Report',
    'transport': 'Kerala Transport Hubs Inventory Report',
    'accommodations': 'Kerala Accommodations Inventory Report',
    'data_quality': 'Data Quality Anomaly Report',
}


def build_report_dataset(report_type, district_slug='', date_from='', date_to=''):
    """
    Build structured, PII-safe report rows from actual PostgreSQL records.
    Never includes passwords, phone numbers, emails, or home addresses.
    """
    rtype = report_type if report_type in REPORT_LABELS else 'tourism_summary'
    title = REPORT_LABELS[rtype]
    generated_at = timezone.now().strftime('%Y-%m-%d %H:%M IST')
    metrics = get_executive_dashboard_metrics(date_from=date_from, date_to=date_to, district_slug=district_slug)

    if rtype == 'tourism_summary':
        headers = ['Module', 'Metric', 'Value', 'Source Note']
        rows = [
            ['Tourists', 'Total Registered Tourists', metrics['tourists']['total'], 'Non-staff auth_user'],
            ['Tourists', 'Active / Inactive Tourists', f"{metrics['tourists']['active']} / {metrics['tourists']['inactive']}", 'Active status'],
            ['Destinations', 'Total Tourist Destinations', metrics['destinations']['total'], 'PostgreSQL destinations'],
            ['Destinations', 'Verified / Pending / Expired', f"{metrics['destinations']['verified']} / {metrics['destinations']['pending']} / {metrics['destinations']['expired']}", 'Verification status'],
            ['Trips', 'Total Saved Trips (Completed)', f"{metrics['trips']['total']} ({metrics['trips']['completed']})", 'SavedTrip records'],
            ['AI', 'Recommendations / Chat Messages', f"{metrics['ai']['recommendations_generated']} / {metrics['ai']['chat_messages']}", 'RecommendationHistory & ChatMessage'],
            ['Transport', 'Hubs (Verified)', f"{metrics['transport']['hubs_total']} ({metrics['transport']['hubs_verified']})", 'TransportHub'],
            ['Accommodations', 'Properties (Verified)', f"{metrics['accommodations']['stays_total']} ({metrics['accommodations']['stays_verified']})", 'Accommodation'],
            ['Safety', 'Festivals Confirmed / Active Alerts / Verified Emergency', f"{metrics['safety']['festivals_confirmed']} / {metrics['safety']['alerts_active']} / {metrics['safety']['emergency_verified']}", 'Phase 6 safety records'],
        ]
    elif rtype == 'district_wise':
        headers = [
            'District', 'Destinations Total', 'Verified', 'Pending',
            'Transport Hubs', 'Verified Stays', 'Tracked Views', 'Favourites', 'Trip Stops', 'Reviews'
        ]
        rows = [
            [
                d['district'], d['destinations_total'], d['destinations_verified'], d['destinations_pending'],
                d['transport_hubs'], d['verified_stays'], d['tracked_views'], d['favourites'],
                d['trip_stops'], d['approved_reviews'],
            ]
            for d in metrics['district_analytics']
        ]
    elif rtype == 'verification_status':
        qs = Destination.objects.select_related('district', 'category').order_by('district__name', 'name')
        if district_slug:
            qs = qs.filter(district__slug=district_slug)
        headers = ['ID', 'Destination', 'District', 'Category', 'Status', 'Source Name', 'Last Verified']
        rows = [
            [
                d.id, d.name, d.district.name, d.category.name, d.verification_status,
                d.source_name or 'N/A', d.last_verified_date.isoformat() if d.last_verified_date else 'Unverified',
            ]
            for d in qs[:500]
        ]
    elif rtype == 'tourist_registrations':
        # Strictly anonymized summary (no password hashes, emails, phone numbers, or home addresses)
        headers = ['Cohort Month', 'New Tourist Accounts', 'Active Accounts in Platform']
        rows = [
            [m['label'], m['count'], metrics['tourists']['active']]
            for m in metrics['tourists']['monthly_registrations']
        ] or [['No date-filtered cohorts', 0, metrics['tourists']['active']]]
    elif rtype == 'trip_reports':
        qs = SavedTrip.objects.select_related('user').prefetch_related('stops').order_by('-created_at')
        if district_slug:
            qs = qs.filter(stops__destination__district__slug=district_slug).distinct()
        headers = ['Trip ID', 'Title', 'Status', 'Start Point', 'Stops', 'Distance (km)', 'Created Date']
        rows = [
            [
                t.id, t.title, t.get_trip_status_display(), t.starting_location_name or 'Kerala',
                t.stops.count(), float(t.total_distance_km or 0), t.created_at.strftime('%Y-%m-%d'),
            ]
            for t in qs[:300]
        ]
    elif rtype == 'transport':
        qs = TransportHub.objects.select_related('district').order_by('district__name', 'hub_type', 'name')
        if district_slug:
            qs = qs.filter(district__slug=district_slug)
        headers = ['ID', 'Hub Name', 'Type', 'Code', 'District', 'Locality', 'Status', 'Source']
        rows = [
            [h.id, h.name, h.get_hub_type_display(), h.code or '-', h.district.name, h.locality or '-', h.verification_status, h.source_name]
            for h in qs
        ]
    elif rtype == 'accommodations':
        qs = Accommodation.objects.select_related('district', 'category').order_by('district__name', 'name')
        if district_slug:
            qs = qs.filter(district__slug=district_slug)
        headers = ['ID', 'Property Name', 'Category', 'District', 'Locality', 'Status', 'Source']
        rows = [
            [a.id, a.name, a.category.name, a.district.name, a.locality or '-', a.verification_status, a.source_name]
            for a in qs
        ]
    else:  # data_quality
        dq = build_comprehensive_quality_center(district_slug=district_slug)
        headers = ['Module', 'Record Name', 'District', 'Issue Summary', 'Admin Path']
        rows = []
        for row in dq['destination_audit']['filtered_rows'][:250]:
            d = row['destination']
            rows.append(['Destination', d.name, d.district.name, '; '.join(row['issues']), f'/admin/destinations/destination/{d.id}/change/'])
        for h in dq['hub_issues'][:100]:
            rows.append(['TransportHub', h['name'], h['district'], '; '.join(h['issues']), h['admin_url']])
        for s in dq['stay_issues'][:100]:
            rows.append(['Accommodation', s['name'], s['district'], '; '.join(s['issues']), s['admin_url']])
        for e in dq['emergency_issues'][:100]:
            rows.append(['EmergencyService', e['name'], e['district'], '; '.join(e['issues']), e['admin_url']])

    return {
        'report_type': rtype,
        'title': title,
        'generated_at': generated_at,
        'headers': headers,
        'rows': rows,
    }


def export_report_csv(dataset):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([dataset['title'], f"Generated: {dataset['generated_at']}"])
    writer.writerow(dataset['headers'])
    for r in dataset['rows']:
        writer.writerow(r)
    return buf.getvalue().encode('utf-8-sig')


def export_report_pdf(dataset):
    buf = io.BytesIO()
    pagesize = landscape(A4) if len(dataset['headers']) > 5 else A4
    doc = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=24, rightMargin=24, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>Kerala Smart Tourism — {escape(dataset['title'])}</b>", styles['Heading2']),
        Paragraph(f"Generated: {escape(dataset['generated_at'])} | Rows: {len(dataset['rows'])} | Sensitive PII excluded.", styles['Normal']),
        Spacer(1, 12),
    ]
    table_data = [[str(h) for h in dataset['headers']]] + [
        [str(cell)[:65] for cell in r] for r in dataset['rows'][:180]
    ]
    tbl = Table(table_data, repeatRows=1)
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0b6e4f')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#cbd5e1')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(tbl)
    doc.build(elements)
    return buf.getvalue()


def _col_letter(idx):
    letters = ''
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _build_sheet_xml(all_rows):
    row_xml = []
    for r_idx, row in enumerate(all_rows, start=1):
        cells = []
        for c_idx, val in enumerate(row, start=1):
            ref = f'{_col_letter(c_idx)}{r_idx}'
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                txt = escape(str(val if val is not None else ''))
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{txt}</t></is></c>')
        row_xml.append(f'<row r="{r_idx}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml)}</sheetData>'
        '</worksheet>'
    )


def export_report_xlsx(dataset):
    """
    Zero-dependency valid OOXML (.xlsx) workbook generator compatible with Excel, LibreOffice & Google Sheets.
    """
    buf = io.BytesIO()
    meta_rows = [
        ['Kerala Smart Tourism Official Export', dataset['title']],
        ['Generated At', dataset['generated_at']],
        ['Total Rows Exported', len(dataset['rows'])],
        ['Privacy Compliance', 'Zero passwords, tokens, or sensitive PII included'],
    ]
    data_rows = [dataset['headers']] + dataset['rows']

    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            '[Content_Types].xml',
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>',
        )
        zf.writestr(
            '_rels/.rels',
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>',
        )
        zf.writestr(
            'xl/workbook.xml',
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets>'
            '<sheet name="Report Data" sheetId="1" r:id="rId1"/>'
            '<sheet name="Metadata" sheetId="2" r:id="rId2"/>'
            '</sheets>'
            '</workbook>',
        )
        zf.writestr(
            'xl/_rels/workbook.xml.rels',
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
            '</Relationships>',
        )
        zf.writestr('xl/worksheets/sheet1.xml', _build_sheet_xml(data_rows))
        zf.writestr('xl/worksheets/sheet2.xml', _build_sheet_xml(meta_rows))
    return buf.getvalue()
