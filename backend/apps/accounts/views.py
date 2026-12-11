"""Authentication and profile API views."""

from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.academics.models import Class, Division
from school_result_system.responses import api_error, api_success

from .models import StudentProfile
from .permissions import IsStudentUser
from .serializers import (
    ChangePasswordSerializer,
    ProfileUpdateSerializer,
    StudentLoginSerializer,
    TeacherLoginSerializer,
    TeacherResetConfirmSerializer,
    TeacherSelfResetRequestSerializer,
    TeacherStudentResetSerializer,
    build_user_payload,
)
from .services import reset_student_password

User = get_user_model()


@api_view(["GET"])
@permission_classes([AllowAny])
def login_options(request):
    """Return active classes and divisions for the Student Login selector."""
    classes = list(
        Class.objects.filter(is_active=True)
        .order_by("display_order", "name")
        .values("id", "name")
    )
    divisions = list(
        Division.objects.filter(is_active=True, school_class__is_active=True)
        .order_by("school_class__display_order", "name")
        .values("id", "name", "school_class_id")
    )
    return api_success(data={"classes": classes, "divisions": divisions})


@api_view(["POST"])
@permission_classes([AllowAny])
def teacher_login(request):
    """Authenticate a Teacher and issue an API token."""
    serializer = TeacherLoginSerializer(data=request.data)
    if not serializer.is_valid():
        return api_error(
            message="Invalid teacher credentials.",
            errors=serializer.errors,
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="authentication_failed",
        )

    user = serializer.validated_data["user"]
    token, _ = Token.objects.get_or_create(user=user)
    return api_success(
        data={
            "token": token.key,
            "role": "teacher",
            "must_change_password": False,
            "user": build_user_payload(user, request=request),
        },
        message="Teacher login successful.",
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def student_login(request):
    """Authenticate a Student, verifying class/division match and password."""
    serializer = StudentLoginSerializer(data=request.data)
    if not serializer.is_valid():
        return api_error(
            message="Invalid student credentials.",
            errors=serializer.errors,
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="authentication_failed",
        )

    user = serializer.validated_data["user"]
    profile = serializer.validated_data["profile"]
    token, _ = Token.objects.get_or_create(user=user)
    refresh = RefreshToken.for_user(user)
    refresh["role"] = "student"
    return api_success(
        data={
            "token": token.key,
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "role": "student",
            "must_change_password": profile.must_change_password,
            "user": build_user_payload(user, request=request),
        },
        message="Student login successful.",
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def token_refresh(request):
    """Refresh an expired JWT access token using a valid refresh token (with rotation)."""
    refresh_str = request.data.get("refresh")
    if not refresh_str:
        return api_error(
            message="Refresh token is required.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="refresh_required",
        )

    serializer = TokenRefreshSerializer(data={"refresh": refresh_str})
    try:
        serializer.is_valid(raise_exception=True)
    except TokenError:
        return api_error(
            message="Session expired or invalid. Please log in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="token_not_valid",
        )
    except Exception:
        return api_error(
            message="Session expired or invalid. Please log in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="token_not_valid",
        )

    # Verify the user and student profile are still active
    try:
        validated = serializer.validated_data
        # Decode user_id from the newly issued access token or incoming refresh token
        incoming = RefreshToken(refresh_str, verify=False)
        user_id = incoming.get("user_id")
        user = User.objects.filter(pk=user_id, is_active=True).first()
        if not user:
            return api_error(
                message="User account is inactive or no longer exists.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="account_inactive",
            )
        if hasattr(user, "student_profile") and not user.student_profile.is_active:
            return api_error(
                message="Student account is inactive.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="account_inactive",
            )
    except TokenError:
        return api_error(
            message="Session expired or invalid. Please log in again.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="token_not_valid",
        )

    return api_success(
        data={
            "access": validated["access"],
            "refresh": validated.get("refresh", refresh_str),
        },
        message="Token refreshed successfully.",
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_logout(request):
    """Invalidate the current API token, blacklist JWT refresh token, and log out."""
    refresh_str = request.data.get("refresh") if isinstance(request.data, dict) else None
    if refresh_str:
        try:
            RefreshToken(refresh_str).blacklist()
        except TokenError:
            pass

    if isinstance(request.auth, Token):
        request.auth.delete()
    else:
        Token.objects.filter(user=request.user).delete()
    logout(request)
    return api_success(data=None, message="Logged out successfully.")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_password(request):
    """Change the authenticated user's password and rotate their API token."""
    serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)

    user = request.user
    with transaction.atomic():
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])

        if hasattr(user, "student_profile") and user.student_profile.must_change_password:
            user.student_profile.must_change_password = False
            user.student_profile.save(update_fields=["must_change_password", "updated_at"])

        Token.objects.filter(user=user).delete()
        new_token = Token.objects.create(user=user)
        new_refresh = RefreshToken.for_user(user)
        if hasattr(user, "student_profile"):
            new_refresh["role"] = "student"

    return api_success(
        data={
            "token": new_token.key,
            "access": str(new_refresh.access_token),
            "refresh": str(new_refresh),
            "must_change_password": False,
        },
        message="Password updated successfully.",
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def reset_password(request):
    """
    Password reset endpoint:
    - Authenticated Teacher resetting a student's password by `register_number`.
    - Teacher self-service password reset request by `email`.
    """
    if request.user.is_authenticated:
        if not hasattr(request.user, "teacher_profile") or not request.user.teacher_profile.is_active:
            return api_error(
                message="Only authorized teachers can reset student passwords.",
                status_code=status.HTTP_403_FORBIDDEN,
                code="forbidden",
            )
        serializer = TeacherStudentResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reg_no = serializer.validated_data["register_number"].strip()
        qs = StudentProfile.objects.select_related("user").filter(
            register_number__iexact=reg_no
        )
        if serializer.validated_data.get("class_id"):
            qs = qs.filter(school_class_id=serializer.validated_data["class_id"])
        if serializer.validated_data.get("division_id"):
            qs = qs.filter(division_id=serializer.validated_data["division_id"])
        matches = list(qs[:2])
        if len(matches) > 1:
            return api_error(
                message=(
                    f"Multiple students have register number '{reg_no}' across divisions. "
                    "Please specify class_id and division_id."
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
                code="ambiguous_student",
            )
        student_profile = matches[0] if matches else None
        if not student_profile:
            return api_error(
                message=f"No student found with register number '{reg_no}'.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="not_found",
            )
        temp_password = reset_student_password(student_profile)
        return api_success(
            data={
                "register_number": student_profile.register_number,
                "temporary_password": temp_password,
                "must_change_password": True,
            },
            message="Student password reset successfully. Student must change it on next login.",
        )

    # Unauthenticated teacher self-service reset request via email
    serializer = TeacherSelfResetRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    email = serializer.validated_data["email"].strip()
    teacher_user = User.objects.filter(
        email__iexact=email,
        teacher_profile__is_active=True,
        is_active=True,
    ).first()
    if teacher_user:
        uid = urlsafe_base64_encode(force_bytes(teacher_user.pk))
        token = default_token_generator.make_token(teacher_user)
        send_mail(
            subject="School Result System — Teacher Password Reset",
            message=(
                f"Use the following reset credentials to set a new password:\n"
                f"UID: {uid}\nToken: {token}\n"
            ),
            from_email="noreply@schoolresultsystem.local",
            recipient_list=[teacher_user.email],
            fail_silently=True,
        )

    # Always return generic success to prevent account enumeration
    return api_success(
        data=None,
        message="If an active teacher account matches that email, reset instructions have been sent.",
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def reset_password_confirm(request):
    """Confirm a teacher self-service password reset using uid and token."""
    serializer = TeacherResetConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        uid = force_str(urlsafe_base64_decode(serializer.validated_data["uid"]))
        user = User.objects.get(pk=uid, teacher_profile__is_active=True, is_active=True)
    except Exception:
        return api_error(
            message="Invalid or expired password reset link.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_reset_token",
        )

    if not default_token_generator.check_token(user, serializer.validated_data["token"]):
        return api_error(
            message="Invalid or expired password reset token.",
            status_code=status.HTTP_400_BAD_REQUEST,
            code="invalid_reset_token",
        )

    new_password = serializer.validated_data["new_password"]
    validate_password(new_password, user=user)
    with transaction.atomic():
        user.set_password(new_password)
        user.save(update_fields=["password"])
        Token.objects.filter(user=user).delete()

    return api_success(data=None, message="Password has been reset successfully.")


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def auth_profile(request):
    """Return or update the authenticated user's own profile."""
    user = request.user
    if request.method == "GET":
        return api_success(data=build_user_payload(user, request=request))

    serializer = ProfileUpdateSerializer(data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    # Students cannot alter academic/identity fields; teachers can update basic profile info
    for field in ("first_name", "last_name", "email"):
        if field in data:
            setattr(user, field, data[field].strip())
    user.save(update_fields=["first_name", "last_name", "email"])

    if hasattr(user, "teacher_profile"):
        tp = user.teacher_profile
        changed = False
        for field in ("phone", "department"):
            if field in data:
                setattr(tp, field, data[field].strip())
                changed = True
        if changed:
            tp.save(update_fields=["phone", "department", "updated_at"])

    return api_success(
        data=build_user_payload(user, request=request),
        message="Profile updated successfully.",
    )


@api_view(["POST"])
@permission_classes([IsStudentUser])
def mark_calendar_revealed(request):
    """Persist today's Asia/Kolkata date after the student completes/skips the daily calendar reveal."""
    today_ist = timezone.now().astimezone(ZoneInfo("Asia/Kolkata")).date()
    profile = request.user.student_profile
    if profile.last_calendar_reveal_date != today_ist:
        profile.last_calendar_reveal_date = today_ist
        profile.save(update_fields=["last_calendar_reveal_date", "updated_at"])
    return api_success(
        data={"last_calendar_reveal_date": today_ist.isoformat()},
        message="Daily calendar reveal recorded.",
    )
