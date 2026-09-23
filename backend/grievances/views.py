from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.contrib.gis.geos import Point
from django.db.models import Q
from rest_framework import viewsets, generics, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse

from .models import (
    Complaint,
    ComplaintLink,
    ReassignmentLog,
    EscalationLog,
    DepartmentReplyLog
)
from .serializers import (
    ComplaintCreateSerializer,
    ComplaintListSerializer,
    ComplaintDetailSerializer,
    ComplaintTrackSerializer,
    ComplaintStatusUpdateSerializer,
    DepartmentReplyCreateSerializer,
    ComplaintReassignSerializer,
    ComplaintReopenSerializer,
    ComplaintFeedbackSerializer,
    DuplicateSplitSerializer
)
from masterdata.models import Category, Department, Ward
from authentication.models import Citizen
from authentication.permissions import IsStaffOrAdmin, IsSuperAdminUser, IsCitizenUser

from .services.location_service import process_complaint_location
from .services.routing_service import calculate_rule_based_routing
from .services.duplicate_service import check_for_duplicate_complaint
from notifications.tasks import send_notification_task, process_department_reply_task

class ComplaintSubmitView(generics.CreateAPIView):
    """
    Submits a new citizen grievance.
    Synchronously runs:
    1. Token generation.
    2. PostGIS location & ward boundary check.
    3. Rule-based deterministic routing.
    4. Trigram similarity duplicate detection.
    Queues all notifications asynchronously via Celery.
    """
    serializer_class = ComplaintCreateSerializer
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=['Grievances'],
        request=ComplaintCreateSerializer,
        responses={201: OpenApiResponse(description="Complaint created successfully with tracking token.")}
    )
    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Identify Citizen
        user = request.user
        if hasattr(user, 'citizen_profile'):
            citizen = user.citizen_profile
        else:
            citizen, _ = Citizen.objects.get_or_create(
                user=user,
                defaults={'phone': user.phone or 'N/A', 'full_name': user.get_full_name() or user.username}
            )

        category = Category.objects.get(id=data['category_id'])
        manual_ward = Ward.objects.filter(id=data['manual_ward_id']).first() if data.get('manual_ward_id') else None

        # GPS point
        point = None
        lat = data.get('latitude')
        lng = data.get('longitude')
        if lat is not None and lng is not None:
            point = Point(lng, lat, srid=4326)

        # 1. PostGIS Location Handling
        detected_ward, effective_ward, loc_manual_review, loc_reason = process_complaint_location(
            point=point,
            manual_ward=manual_ward
        )

        # 2. Rule-Based Routing
        routing_info = calculate_rule_based_routing(category)

        # 3. Rule-Based Duplicate Detection (pg_trgm)
        primary_complaint, similarity_score = check_for_duplicate_complaint(
            category=category,
            effective_ward=effective_ward,
            description=data['description']
        )

        # Combine review flags
        review_reasons = []
        if loc_manual_review:
            review_reasons.append(loc_reason)
        if routing_info['requires_manual_review']:
            review_reasons.append(routing_info['manual_review_reason'])

        requires_review = bool(review_reasons)
        manual_review_reason = " | ".join(review_reasons)

        token = Complaint.generate_token()
        is_duplicate = primary_complaint is not None

        complaint = Complaint.objects.create(
            token=token,
            citizen=citizen,
            category=category,
            department=None if is_duplicate else routing_info['department'],
            title=data['title'],
            description=data['description'],
            status=Complaint.Status.SUBMITTED if is_duplicate else routing_info['status'],
            priority=routing_info['priority'],
            location=point,
            manual_ward=manual_ward,
            detected_ward=detected_ward,
            effective_ward=effective_ward,
            requires_manual_review=requires_review,
            manual_review_reason=manual_review_reason,
            is_duplicate=is_duplicate,
            image=data.get('image'),
            voice_note=data.get('voice_note'),
            assigned_at=None if is_duplicate else routing_info['assigned_at'],
            resolution_deadline=None if is_duplicate else routing_info['resolution_deadline'],
            dept_notified_at=None if is_duplicate else routing_info['dept_notified_at'],
            reply_deadline=None if is_duplicate else routing_info['reply_deadline'],
        )

        if is_duplicate:
            # Create duplicate link
            ComplaintLink.objects.create(
                primary_complaint=primary_complaint,
                duplicate_complaint=complaint,
                similarity_score=similarity_score
            )
            # Notify citizen of duplicate linkage (do NOT notify department head)
            dup_msg = (
                f"Your grievance {complaint.token} has been registered. "
                f"A similar issue in Ward {effective_ward.number if effective_ward else 'your area'} "
                f"is already being addressed under tracking token {primary_complaint.token}. "
                f"You will automatically receive progress updates."
            )
            send_notification_task.delay(
                recipient=citizen.phone,
                message_type='DUPLICATE_NOTICE',
                content=dup_msg,
                complaint_id=complaint.id
            )
        else:
            # Notify Citizen
            cit_msg = (
                f"Your grievance has been submitted successfully! "
                f"Tracking Token: {complaint.token}. "
                f"Category: {category.name}. "
                f"Expected resolution within {category.default_sla_hours} hours."
            )
            send_notification_task.delay(
                recipient=citizen.phone,
                message_type='CITIZEN_SUBMISSION_CONFIRM',
                content=cit_msg,
                complaint_id=complaint.id
            )

            # Notify Department Head if assigned and confirmed phone exists
            dept = complaint.department
            if dept and dept.effective_phone and not requires_review:
                dept_msg = (
                    f"New grievance assigned: [{complaint.token}] {complaint.title}. "
                    f"Priority: {complaint.priority}. SLA: {category.default_sla_hours} hours."
                )
                send_notification_task.delay(
                    recipient=dept.effective_phone,
                    message_type='DEPT_NEW_ASSIGNMENT',
                    content=dept_msg,
                    complaint_id=complaint.id
                )

        return Response({
            'message': 'Grievance submitted successfully.',
            'id': complaint.id,
            'token': complaint.token,
            'status': complaint.status,
            'is_duplicate': is_duplicate,
            'primary_token': primary_complaint.token if primary_complaint else None,
            'requires_manual_review': complaint.requires_manual_review,
            'manual_review_reason': complaint.manual_review_reason,
            'ward': effective_ward.number if effective_ward else None,
        }, status=status.HTTP_201_CREATED)


class ComplaintTrackView(generics.RetrieveAPIView):
    """
    Public citizen tracking endpoint.
    Retrieves full grievance status timeline and replies by human-readable token.
    """
    serializer_class = ComplaintTrackSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = 'token'
    queryset = Complaint.objects.select_related('category', 'department', 'effective_ward').prefetch_related('replies')


class ComplaintReopenView(generics.GenericAPIView):
    """
    Citizen reopens a Resolved complaint within the configurable window (default 7 days).
    """
    permission_classes = [permissions.AllowAny]
    serializer_class = ComplaintReopenSerializer

    @extend_schema(
        tags=['Grievances'],
        request=ComplaintReopenSerializer,
        responses={200: OpenApiResponse(description="Complaint reopened successfully.")}
    )
    def post(self, request, token):
        complaint = generics.get_object_or_404(Complaint, token=token)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data['reason']

        if complaint.status != Complaint.Status.RESOLVED:
            return Response(
                {'error': f"Only resolved complaints can be reopened (current status: {complaint.get_status_display()})."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not complaint.can_reopen():
            return Response(
                {
                    'error': (
                        f"Reopen window has expired ({settings.COMPLAINT_REOPEN_WINDOW_DAYS} days from resolution). "
                        f"Please submit a new grievance."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        complaint.status = Complaint.Status.UNDER_REVIEW
        complaint.reopen_count += 1
        complaint.reopened_at = timezone.now()
        complaint.reopen_reason = reason
        complaint.save(update_fields=['status', 'reopen_count', 'reopened_at', 'reopen_reason'])

        # Notify Citizen and Department
        send_notification_task.delay(
            recipient=complaint.citizen.phone,
            message_type='COMPLAINT_REOPENED_CITIZEN',
            content=f"Your grievance {complaint.token} has been reopened. Reason: {reason}",
            complaint_id=complaint.id
        )
        if complaint.department and complaint.department.effective_phone:
            send_notification_task.delay(
                recipient=complaint.department.effective_phone,
                message_type='COMPLAINT_REOPENED_DEPT',
                content=f"Citizen has reopened grievance {complaint.token}. Reason: {reason}",
                complaint_id=complaint.id
            )

        return Response({
            'message': 'Grievance reopened successfully.',
            'token': complaint.token,
            'status': complaint.status,
            'reopen_count': complaint.reopen_count
        }, status=status.HTTP_200_OK)


class ComplaintFeedbackView(generics.GenericAPIView):
    """
    Submits citizen rating (1-5) and feedback on a resolved grievance.
    """
    permission_classes = [permissions.AllowAny]
    serializer_class = ComplaintFeedbackSerializer

    @extend_schema(
        tags=['Grievances'],
        request=ComplaintFeedbackSerializer,
        responses={200: OpenApiResponse(description="Feedback submitted.")}
    )
    def post(self, request, token):
        complaint = generics.get_object_or_404(Complaint, token=token)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        complaint.citizen_rating = serializer.validated_data['rating']
        complaint.citizen_feedback = serializer.validated_data.get('feedback', '')
        complaint.feedback_submitted_at = timezone.now()
        complaint.save(update_fields=['citizen_rating', 'citizen_feedback', 'feedback_submitted_at'])

        return Response({'message': 'Thank you for submitting your feedback.'}, status=status.HTTP_200_OK)


class ComplaintViewSet(viewsets.ModelViewSet):
    """
    Staff / Super Admin ViewSet for Complaint lifecycle.
    Enforces RBAC at the queryset level:
    - Department Heads can ONLY see and act on their own department's complaints.
    - Super Admins can see and act on all complaints across the municipality.
    """
    permission_classes = [IsStaffOrAdmin]

    def get_serializer_class(self):
        if self.action in ['list']:
            return ComplaintListSerializer
        return ComplaintDetailSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Complaint.objects.select_related(
            'category', 'department', 'effective_ward', 'citizen'
        ).prefetch_related('replies', 'reassignment_history', 'escalations', 'linked_duplicates')

        # RBAC Queryset Enforcement
        if user.is_dept_head():
            qs = qs.filter(department=user.department)
        elif not user.is_super_admin():
            # Citizens shouldn't access this staff viewset
            return Complaint.objects.none()

        # Query Filters
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param.upper())

        category_param = self.request.query_params.get('category')
        if category_param:
            qs = qs.filter(category_id=category_param)

        ward_param = self.request.query_params.get('ward')
        if ward_param:
            qs = qs.filter(effective_ward__number=ward_param)

        priority_param = self.request.query_params.get('priority')
        if priority_param:
            qs = qs.filter(priority=priority_param.upper())

        manual_review = self.request.query_params.get('manual_review')
        if manual_review is not None:
            qs = qs.filter(requires_manual_review=manual_review.lower() in ('1', 'true'))

        is_duplicate = self.request.query_params.get('is_duplicate')
        if is_duplicate is not None:
            qs = qs.filter(is_duplicate=is_duplicate.lower() in ('1', 'true'))

        breached = self.request.query_params.get('breached')
        if breached is not None:
            is_breached = breached.lower() in ('1', 'true')
            qs = qs.filter(Q(is_resolution_breached=is_breached) | Q(is_reply_breached=is_breached))

        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(token__icontains=search) |
                Q(title__icontains=search) |
                Q(description__icontains=search) |
                Q(citizen__phone__icontains=search)
            )

        return qs.order_by('-created_at')

    @extend_schema(
        tags=['Grievances'],
        request=ComplaintStatusUpdateSerializer,
        responses={200: OpenApiResponse(description="Complaint status updated.")}
    )
    @action(detail=True, methods=['patch'], url_path='update-status')
    def update_status(self, request, pk=None):
        """Update complaint status (e.g. IN_PROGRESS, RESOLVED, CLOSED) with resolution proof."""
        complaint = self.get_object()
        serializer = ComplaintStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data['status']
        res_notes = serializer.validated_data.get('resolution_notes', '')
        res_proof = request.FILES.get('resolution_proof')

        complaint.status = new_status
        if res_notes:
            complaint.resolution_notes = res_notes
        if res_proof:
            complaint.resolution_proof = res_proof

        if new_status == Complaint.Status.RESOLVED:
            complaint.resolved_at = timezone.now()
        elif new_status == Complaint.Status.CLOSED:
            complaint.closed_at = timezone.now()

        complaint.save()

        # Notify citizen and linked duplicate citizens of resolution
        if new_status == Complaint.Status.RESOLVED:
            msg = f"Your grievance {complaint.token} has been RESOLVED. Resolution remarks: {res_notes or 'Resolved on-site.'}"
            send_notification_task.delay(
                recipient=complaint.citizen.phone,
                message_type='STATUS_RESOLVED_CITIZEN',
                content=msg,
                complaint_id=complaint.id
            )
            # Notify linked duplicates
            for link in complaint.linked_duplicates.filter(is_split=False):
                dup = link.duplicate_complaint
                dup.status = Complaint.Status.RESOLVED
                dup.resolved_at = complaint.resolved_at
                dup.resolution_notes = f"Resolved via primary grievance {complaint.token}."
                dup.save(update_fields=['status', 'resolved_at', 'resolution_notes'])
                send_notification_task.delay(
                    recipient=dup.citizen.phone,
                    message_type='DUPLICATE_RESOLVED_CITIZEN',
                    content=f"Good news! The reported issue in your ward ({dup.token}) has been RESOLVED.",
                    complaint_id=dup.id
                )

        return Response(ComplaintDetailSerializer(complaint).data)

    @extend_schema(
        tags=['Grievances'],
        request=DepartmentReplyCreateSerializer,
        responses={201: OpenApiResponse(description="Reply submitted. Queued for AI plain-language simplification.")}
    )
    @action(detail=True, methods=['post'], url_path='add-reply')
    def add_reply(self, request, pk=None):
        """
        Department head submits free-text response.
        Marks reply SLA as fulfilled and queues async AI simplification.
        """
        complaint = self.get_object()
        serializer = DepartmentReplyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        raw_text = serializer.validated_data['raw_text']
        reply = DepartmentReplyLog.objects.create(
            complaint=complaint,
            department=complaint.department or request.user.department,
            author=request.user,
            raw_text=raw_text,
            ai_processing_status=DepartmentReplyLog.AIStatus.PENDING
        )

        # Fulfill Reply SLA
        complaint.dept_replied_at = timezone.now()
        complaint.save(update_fields=['dept_replied_at'])

        # Queue async AI plain-language simplification and citizen dispatch
        process_department_reply_task.delay(reply.id)

        return Response({
            'message': 'Reply submitted and queued for plain-language delivery.',
            'reply_id': reply.id,
            'raw_text': reply.raw_text,
        }, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=['Grievances'],
        request=ComplaintReassignSerializer,
        responses={200: OpenApiResponse(description="Complaint reassigned with fresh SLA window.")}
    )
    @action(detail=True, methods=['post'], url_path='reassign', permission_classes=[IsSuperAdminUser])
    def reassign(self, request, pk=None):
        """
        Super Admin manually reassigns complaint to a different department.
        Per core design rule:
        - Grants a FRESH SLA window from the moment of reassignment.
        - Records ReassignmentLog with old/new deadlines and author.
        """
        complaint = self.get_object()
        serializer = ComplaintReassignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        to_dept = Department.objects.get(id=serializer.validated_data['to_department_id'])
        reason = serializer.validated_data['reason']

        now = timezone.now()
        old_deadline = complaint.resolution_deadline
        new_res_deadline = now + timedelta(hours=complaint.category.default_sla_hours)
        new_reply_deadline = now + timedelta(hours=complaint.category.default_reply_sla_hours)

        ReassignmentLog.objects.create(
            complaint=complaint,
            from_department=complaint.department,
            to_department=to_dept,
            reassigned_by=request.user,
            reason=reason,
            old_resolution_deadline=old_deadline,
            new_resolution_deadline=new_res_deadline
        )

        # Apply fresh SLA window
        complaint.department = to_dept
        complaint.status = Complaint.Status.ASSIGNED
        complaint.assigned_at = now
        complaint.resolution_deadline = new_res_deadline
        complaint.dept_notified_at = now
        complaint.reply_deadline = new_reply_deadline
        complaint.dept_replied_at = None
        complaint.reply_reminder_count = 0
        complaint.is_resolution_breached = False
        complaint.is_reply_breached = False
        complaint.requires_manual_review = False
        complaint.save()

        # Notify new department head
        if to_dept.effective_phone:
            send_notification_task.delay(
                recipient=to_dept.effective_phone,
                message_type='DEPT_REASSIGNED_ASSIGNMENT',
                content=f"Reassigned grievance [{complaint.token}]: {complaint.title}. Fresh SLA: {complaint.category.default_sla_hours}h.",
                complaint_id=complaint.id
            )

        return Response({
            'message': f"Complaint successfully reassigned to {to_dept.name} with fresh SLA window.",
            'complaint': ComplaintDetailSerializer(complaint).data
        }, status=status.HTTP_200_OK)


class DuplicateLinkSplitView(generics.GenericAPIView):
    """
    Department Head splits a wrongly-linked duplicate back into an independently-routed complaint.
    """
    permission_classes = [IsStaffOrAdmin]
    serializer_class = DuplicateSplitSerializer

    @extend_schema(
        tags=['Grievances'],
        request=DuplicateSplitSerializer,
        responses={200: OpenApiResponse(description="Duplicate successfully split into independent complaint.")}
    )
    def post(self, request, pk):
        link = generics.get_object_or_404(ComplaintLink, id=pk, is_split=False)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data.get('reason', '')

        # Mark link as split
        link.is_split = True
        link.split_at = timezone.now()
        link.split_by = request.user
        link.split_reason = reason
        link.save()

        # Update duplicate complaint to independent routing
        dup = link.duplicate_complaint
        dup.is_duplicate = False
        dup.status = Complaint.Status.ASSIGNED
        dup.department = link.primary_complaint.department or request.user.department
        now = timezone.now()
        dup.assigned_at = now
        dup.resolution_deadline = now + timedelta(hours=dup.category.default_sla_hours)
        dup.dept_notified_at = now
        dup.reply_deadline = now + timedelta(hours=dup.category.default_reply_sla_hours)
        dup.save()

        # Notify citizen
        send_notification_task.delay(
            recipient=dup.citizen.phone,
            message_type='DUPLICATE_SPLIT_NOTICE',
            content=f"Your grievance {dup.token} is now being processed independently by {dup.department.name}.",
            complaint_id=dup.id
        )

        return Response({
            'message': f"Duplicate {dup.token} split successfully into an independent complaint.",
            'complaint': ComplaintDetailSerializer(dup).data
        }, status=status.HTTP_200_OK)
