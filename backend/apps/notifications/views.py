"""Serializers and API views for targeted notifications and student read tracking."""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission, IsAuthenticated

from apps.accounts.permissions import IsStudentUser, IsTeacherUser
from school_result_system.responses import api_error, api_success

from .models import Notification, NotificationRecipient, TeacherNotificationRecipient
from .services import create_notification_for_audience


class IsTeacherOrStaff(BasePermission):
    """Allow active teachers or Principal/staff users to publish announcements."""

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_staff or user.is_superuser:
            return True
        return hasattr(user, "teacher_profile") and user.teacher_profile.is_active


class NotificationSerializer(serializers.ModelSerializer):
    target_class_name = serializers.CharField(source="target_class.name", read_only=True)
    target_division_name = serializers.CharField(source="target_division.name", read_only=True)
    target_student_regno = serializers.CharField(source="target_student.register_number", read_only=True)
    recipients_count = serializers.IntegerField(source="recipients.count", read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "title",
            "message",
            "target_type",
            "target_class",
            "target_class_name",
            "target_division",
            "target_division_name",
            "target_student",
            "target_student_regno",
            "target_teacher",
            "notification_type",
            "expires_at",
            "recipients_count",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "target_class_name",
            "target_division_name",
            "target_student_regno",
            "recipients_count",
            "created_at",
        ]

    def validate(self, attrs):
        target_type = attrs.get("target_type", getattr(self.instance, "target_type", "all"))
        if target_type == "class" and not attrs.get("target_class", getattr(self.instance, "target_class", None)):
            raise serializers.ValidationError({"target_class": "Select a target class."})
        if target_type == "division" and not attrs.get("target_division", getattr(self.instance, "target_division", None)):
            raise serializers.ValidationError({"target_division": "Select a target division."})
        if target_type == "student" and not attrs.get("target_student", getattr(self.instance, "target_student", None)):
            raise serializers.ValidationError({"target_student": "Select a target student."})
        if target_type == "teacher" and not attrs.get("target_teacher", getattr(self.instance, "target_teacher", None)):
            raise serializers.ValidationError({"target_teacher": "Select a target teacher."})
        return attrs


class NotificationViewSet(viewsets.ModelViewSet):
    """Notification endpoints for Teachers (send/manage) and Students (view/mark read)."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    pagination_class = None

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsTeacherOrStaff()]
        if self.action in ("teacher_inbox", "teacher_mark_read", "teacher_mark_all_read"):
            return [IsTeacherUser()]
        if self.action == "mark_read":
            return [IsStudentUser()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = Notification.objects.select_related(
            "target_class",
            "target_division",
            "target_student",
        ).prefetch_related("recipients")
        user = getattr(self.request, "user", None)
        if (
            user
            and user.is_authenticated
            and not (user.is_staff or user.is_superuser or (hasattr(user, "teacher_profile") and user.teacher_profile.is_active))
            and hasattr(user, "student_profile")
            and user.student_profile.is_active
        ):
            qs = qs.filter(recipients__student__student_profile=user.student_profile).distinct()
        return qs

    def list(self, request, *args, **kwargs):
        user = request.user
        if hasattr(user, "teacher_profile") and user.teacher_profile.is_active:
            qs = self.get_queryset()
            class_id = request.query_params.get("school_class")
            div_id = request.query_params.get("division")
            if class_id and div_id:
                qs = qs.filter(
                    Q(target_type="division", target_division_id=div_id)
                    | Q(
                        target_type="student",
                        target_student__school_class_id=class_id,
                        target_student__division_id=div_id,
                    )
                )
            elif div_id:
                qs = qs.filter(Q(target_division_id=div_id) | Q(target_student__division_id=div_id))
            return api_success(data=self.get_serializer(qs, many=True).data)

        if hasattr(user, "student_profile") and user.student_profile.is_active:
            include_expired = request.query_params.get("include_expired", "false").lower() == "true"
            now = timezone.now()
            recs = NotificationRecipient.objects.select_related("notification").filter(
                student__student_profile=user.student_profile
            )
            if not include_expired:
                recs = recs.filter(
                    Q(notification__expires_at__isnull=True) | Q(notification__expires_at__gte=now)
                )

            unread_count = recs.filter(is_read=False).count()
            data = [
                {
                    "id": rec.notification_id,
                    "recipient_id": rec.id,
                    "title": rec.notification.title,
                    "message": rec.notification.message,
                    "notification_type": rec.notification.notification_type,
                    "target_type": rec.notification.target_type,
                    "expires_at": rec.notification.expires_at.isoformat() if rec.notification.expires_at else None,
                    "created_at": rec.notification.created_at.isoformat(),
                    "is_read": rec.is_read,
                    "read_at": rec.read_at.isoformat() if rec.read_at else None,
                }
                for rec in recs
            ]
            return api_success(data=data, meta={"unread_count": unread_count})

        return api_error(message="Forbidden.", status_code=403)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data

        # Prevent duplicate notifications from rapid repeated requests
        recent_cutoff = timezone.now() - timedelta(seconds=15)
        is_duplicate = Notification.objects.filter(
            created_by=request.user,
            title=d["title"].strip(),
            message=d["message"].strip(),
            target_type=d.get("target_type", "all"),
            target_class=d.get("target_class"),
            target_division=d.get("target_division"),
            target_student=d.get("target_student"),
            target_teacher=d.get("target_teacher"),
            created_at__gte=recent_cutoff,
        ).exists()
        if is_duplicate:
            return api_error(
                message="This notification was already sent moments ago.",
                status_code=status.HTTP_409_CONFLICT,
                code="duplicate_notification",
            )

        notif, count = create_notification_for_audience(
            title=d["title"],
            message=d["message"],
            target_type=d.get("target_type", "all"),
            target_class=d.get("target_class"),
            target_division=d.get("target_division"),
            target_student=d.get("target_student"),
            target_teacher=d.get("target_teacher"),
            notification_type=d.get("notification_type", "announcement"),
            created_by=request.user,
            expires_at=d.get("expires_at"),
            include_teachers=bool(request.data.get("include_teachers", False)),
        )
        return api_success(
            data=self.get_serializer(notif).data,
            message=f"Notification sent to {count} recipient(s).",
            status_code=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()
        return api_success(
            data=self.get_serializer(instance).data,
            message="Notification updated.",
        )

    def destroy(self, request, *args, **kwargs):
        self.get_object().delete()
        return api_success(data=None, message="Notification deleted.")

    @action(detail=True, methods=["post"], url_path="read")
    def mark_read(self, request, pk=None):
        """Mark the authenticated student's notification as read."""
        rec = NotificationRecipient.objects.filter(
            notification_id=pk,
            student__student_profile=request.user.student_profile,
        ).first()
        if not rec:
            return api_error(message="Notification not found for your account.", status_code=404)

        if not rec.is_read:
            rec.is_read = True
            rec.read_at = timezone.now()
            rec.save(update_fields=["is_read", "read_at"])

        now = timezone.now()
        unread_count = (
            NotificationRecipient.objects.filter(
                student__student_profile=request.user.student_profile,
                is_read=False,
            )
            .filter(
                Q(notification__expires_at__isnull=True) | Q(notification__expires_at__gte=now)
            )
            .count()
        )
        return api_success(
            data={"id": rec.notification_id, "is_read": True, "unread_count": unread_count},
            message="Notification marked as read.",
        )

    @action(detail=False, methods=["get"], url_path="teacher-inbox")
    def teacher_inbox(self, request):
        """Return notifications delivered to the authenticated teacher with unread count."""
        now = timezone.now()
        recs = (
            TeacherNotificationRecipient.objects.select_related(
                "notification",
                "notification__created_by",
            )
            .filter(teacher=request.user.teacher_profile)
            .filter(
                Q(notification__expires_at__isnull=True) | Q(notification__expires_at__gte=now)
            )
            .order_by("-notification__created_at")
        )
        unread_count = recs.filter(is_read=False).count()
        data = [
            {
                "id": rec.notification_id,
                "recipient_id": rec.id,
                "title": rec.notification.title,
                "message": rec.notification.message,
                "notification_type": rec.notification.notification_type,
                "target_type": rec.notification.target_type,
                "sender_name": (
                    (rec.notification.created_by.get_full_name() or rec.notification.created_by.username)
                    if rec.notification.created_by
                    else "School Administration"
                ),
                "created_at": rec.notification.created_at.isoformat(),
                "is_read": rec.is_read,
                "read_at": rec.read_at.isoformat() if rec.read_at else None,
            }
            for rec in recs
        ]
        return api_success(data=data, meta={"unread_count": unread_count})

    @action(detail=True, methods=["post"], url_path="teacher-read")
    def teacher_mark_read(self, request, pk=None):
        """Mark a specific teacher notification as read."""
        rec = TeacherNotificationRecipient.objects.filter(
            notification_id=pk,
            teacher=request.user.teacher_profile,
        ).first()
        if not rec:
            return api_error(message="Notification not found for your account.", status_code=404)

        if not rec.is_read:
            rec.is_read = True
            rec.read_at = timezone.now()
            rec.save(update_fields=["is_read", "read_at"])

        now = timezone.now()
        unread_count = (
            TeacherNotificationRecipient.objects.filter(
                teacher=request.user.teacher_profile,
                is_read=False,
            )
            .filter(
                Q(notification__expires_at__isnull=True) | Q(notification__expires_at__gte=now)
            )
            .count()
        )
        return api_success(
            data={"id": rec.notification_id, "is_read": True, "unread_count": unread_count},
            message="Notification marked as read.",
        )

    @action(detail=False, methods=["post"], url_path="teacher-read-all")
    def teacher_mark_all_read(self, request):
        """Mark all unread teacher notifications as read."""
        now = timezone.now()
        updated = TeacherNotificationRecipient.objects.filter(
            teacher=request.user.teacher_profile,
            is_read=False,
        ).update(is_read=True, read_at=now)
        return api_success(
            data={"updated_count": updated, "unread_count": 0},
            message="All notifications marked as read.",
        )
