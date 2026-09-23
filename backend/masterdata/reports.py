import io
from datetime import timedelta
from django.utils import timezone
from django.db.models import Count, Avg, F, Q
from grievances.models import Complaint, EscalationLog, ComplaintLink
from masterdata.models import Department, Category, Ward

def get_system_summary_stats():
    """Calculates comprehensive municipal performance metrics."""
    total = Complaint.objects.count()
    if total == 0:
        return {
            'total_complaints': 0,
            'by_status': {},
            'by_priority': {},
            'by_category': [],
            'by_department': [],
            'sla_compliance_rate': 100.0,
            'avg_resolution_hours': 0.0,
            'duplicate_rate': 0.0,
            'total_escalations': 0,
            'manual_review_pending': 0,
        }

    # By status
    status_counts = dict(
        Complaint.objects.values_list('status').annotate(c=Count('id'))
    )

    # By priority
    priority_counts = dict(
        Complaint.objects.values_list('priority').annotate(c=Count('id'))
    )

    # By category
    cat_counts = [
        {
            'category_name': c['name'],
            'count': Complaint.objects.filter(category_id=c['id']).count()
        }
        for c in Category.objects.values('id', 'name')
    ]

    # By department
    dept_counts = [
        {
            'department_name': d['name'],
            'count': Complaint.objects.filter(department_id=d['id']).count()
        }
        for d in Department.objects.values('id', 'name')
    ]

    # SLA Compliance (% of resolved complaints resolved before deadline)
    resolved_qs = Complaint.objects.filter(status=Complaint.Status.RESOLVED)
    resolved_count = resolved_qs.count()
    
    if resolved_count > 0:
        compliant_count = resolved_qs.filter(
            resolution_deadline__isnull=False,
            resolved_at__lte=F('resolution_deadline')
        ).count()
        sla_compliance_rate = round((compliant_count / resolved_count) * 100, 1)
        
        # Average resolution time in hours
        total_seconds = sum(
            (c.resolved_at - c.created_at).total_seconds()
            for c in resolved_qs if c.resolved_at and c.created_at
        )
        avg_resolution_hours = round(total_seconds / (resolved_count * 3600), 1)
    else:
        sla_compliance_rate = 100.0
        avg_resolution_hours = 0.0

    # Duplicate rate
    duplicate_count = Complaint.objects.filter(is_duplicate=True).count()
    duplicate_rate = round((duplicate_count / total) * 100, 1)

    # Escalations
    total_escalations = EscalationLog.objects.count()

    # Manual review pending
    manual_review_pending = Complaint.objects.filter(
        requires_manual_review=True,
        status__in=[Complaint.Status.SUBMITTED, Complaint.Status.UNDER_REVIEW]
    ).count()

    return {
        'total_complaints': total,
        'by_status': status_counts,
        'by_priority': priority_counts,
        'by_category': cat_counts,
        'by_department': dept_counts,
        'sla_compliance_rate': sla_compliance_rate,
        'avg_resolution_hours': avg_resolution_hours,
        'duplicate_rate': duplicate_rate,
        'total_escalations': total_escalations,
        'manual_review_pending': manual_review_pending,
    }


def generate_pdf_report() -> bytes:
    """Generates municipal executive PDF report using reportlab."""
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40
    )
    styles = getSampleStyleSheet()
    story = []

    # Title
    title_style = ParagraphStyle(
        'CivicTitle',
        parent=styles['Heading1'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#0F172A'),
        spaceAfter=10
    )
    story.append(Paragraph("Citizen Grievance Management System (CGMS)", title_style))
    story.append(Paragraph("Kathmandu Metropolitan City — Grievance & SLA Performance Audit", styles['Normal']))
    story.append(Spacer(1, 15))

    stats = get_system_summary_stats()

    # Key Metrics Table
    summary_data = [
        ["Total Grievances Filed", str(stats['total_complaints']), "SLA Resolution Compliance", f"{stats['sla_compliance_rate']}%"],
        ["Avg Resolution Time", f"{stats['avg_resolution_hours']} hrs", "Duplicate Complaint Rate", f"{stats['duplicate_rate']}%"],
        ["Total Escalation Alerts", str(stats['total_escalations']), "Pending Manual Review", str(stats['manual_review_pending'])],
    ]
    t = Table(summary_data, colWidths=[150, 100, 150, 100])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F8FAFC')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
    ]))
    story.append(t)
    story.append(Spacer(1, 20))

    # Department Breakdown
    story.append(Paragraph("Department Grievance Breakdown", styles['Heading2']))
    dept_rows = [["Department Name", "Grievance Count"]]
    for item in stats['by_department']:
        dept_rows.append([item['department_name'], str(item['count'])])
    
    t_dept = Table(dept_rows, colWidths=[350, 150])
    t_dept.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2563EB')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('PADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(t_dept)
    story.append(Spacer(1, 20))

    # Recent Complaints
    story.append(Paragraph("Recent Grievances Snapshot", styles['Heading2']))
    complaint_rows = [["Token", "Category", "Ward", "Status", "Priority"]]
    for c in Complaint.objects.order_by('-created_at')[:15]:
        complaint_rows.append([
            c.token,
            c.category.name if c.category else 'N/A',
            f"Ward {c.effective_ward.number}" if c.effective_ward else 'Unassigned',
            c.get_status_display(),
            c.get_priority_display(),
        ])

    t_comp = Table(complaint_rows, colWidths=[110, 140, 90, 90, 70])
    t_comp.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#334155')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('PADDING', (0, 0), (-1, -1), 4),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
    ]))
    story.append(t_comp)

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


def generate_excel_report() -> bytes:
    """Generates structured municipal Excel workbook using openpyxl."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    wb = openpyxl.Workbook()

    # Sheet 1: Summary KPI
    ws_kpi = wb.active
    ws_kpi.title = "Executive Summary"
    stats = get_system_summary_stats()

    header_font = Font(name="Calibri", size=14, bold=True, color="1E293B")
    ws_kpi["A1"] = "Kathmandu Metropolitan City - CGMS Performance Report"
    ws_kpi["A1"].font = header_font
    ws_kpi["A2"] = f"Generated on: {timezone.now().strftime('%Y-%m-%d %H:%M:%S')}"

    kpis = [
        ("Total Complaints Submitted", stats['total_complaints']),
        ("SLA Resolution Compliance Rate (%)", stats['sla_compliance_rate']),
        ("Average Resolution Time (Hours)", stats['avg_resolution_hours']),
        ("Duplicate Detection Rate (%)", stats['duplicate_rate']),
        ("Total SLA / Routing Escalations", stats['total_escalations']),
        ("Complaints Requiring Manual Review", stats['manual_review_pending']),
    ]

    th_font = Font(bold=True, color="FFFFFF")
    th_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")

    ws_kpi.cell(row=4, column=1, value="Key Performance Indicator").font = th_font
    ws_kpi.cell(row=4, column=1).fill = th_fill
    ws_kpi.cell(row=4, column=2, value="Value").font = th_font
    ws_kpi.cell(row=4, column=2).fill = th_fill

    for idx, (label, val) in enumerate(kpis, start=5):
        ws_kpi.cell(row=idx, column=1, value=label)
        ws_kpi.cell(row=idx, column=2, value=val)

    # Sheet 2: All Complaints Detailed
    ws_comp = wb.create_sheet(title="All Complaints")
    headers = [
        "Token", "Title", "Citizen Phone", "Category", "Department",
        "Ward", "Priority", "Status", "Is Duplicate", "Resolution SLA Hours",
        "Created At", "Resolved At", "Rating (1-5)"
    ]

    for col_idx, h in enumerate(headers, start=1):
        cell = ws_comp.cell(row=1, column=col_idx, value=h)
        cell.font = th_font
        cell.fill = th_fill

    for r_idx, c in enumerate(Complaint.objects.select_related('category', 'department', 'effective_ward', 'citizen').order_by('-created_at'), start=2):
        ws_comp.cell(row=r_idx, column=1, value=c.token)
        ws_comp.cell(row=r_idx, column=2, value=c.title)
        ws_comp.cell(row=r_idx, column=3, value=c.citizen.phone if c.citizen else '')
        ws_comp.cell(row=r_idx, column=4, value=c.category.name if c.category else '')
        ws_comp.cell(row=r_idx, column=5, value=c.department.name if c.department else 'Unassigned')
        ws_comp.cell(row=r_idx, column=6, value=c.effective_ward.number if c.effective_ward else '')
        ws_comp.cell(row=r_idx, column=7, value=c.priority)
        ws_comp.cell(row=r_idx, column=8, value=c.status)
        ws_comp.cell(row=r_idx, column=9, value="YES" if c.is_duplicate else "NO")
        ws_comp.cell(row=r_idx, column=10, value=c.category.default_sla_hours if c.category else 0)
        ws_comp.cell(row=r_idx, column=11, value=c.created_at.strftime('%Y-%m-%d %H:%M') if c.created_at else '')
        ws_comp.cell(row=r_idx, column=12, value=c.resolved_at.strftime('%Y-%m-%d %H:%M') if c.resolved_at else '')
        ws_comp.cell(row=r_idx, column=13, value=c.citizen_rating or '')

    # Auto-adjust column widths
    for sheet in [ws_kpi, ws_comp]:
        for col in sheet.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            sheet.column_dimensions[col_letter].width = max(max_len + 3, 12)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
