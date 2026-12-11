"""Admin registrations for Notification and NotificationRecipient."""

from django.contrib import admin

from .models import Notification, NotificationRecipient, TeacherNotificationRecipient


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "target_type", "notification_type", "created_at", "expires_at")
    list_filter = ("target_type", "notification_type")


@admin.register(NotificationRecipient)
class NotificationRecipientAdmin(admin.ModelAdmin):
    list_display = ("notification", "student", "is_read", "read_at")
    list_filter = ("is_read",)


@admin.register(TeacherNotificationRecipient)
class TeacherNotificationRecipientAdmin(admin.ModelAdmin):
    list_display = ("notification", "teacher", "is_read", "read_at")
    list_filter = ("is_read",)
