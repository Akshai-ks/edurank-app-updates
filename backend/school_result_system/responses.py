"""Shared API response helpers and DRF exception handler."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_success(data=None, message="Success", status_code=status.HTTP_200_OK, meta=None):
    """Return a standardized successful JSON response."""
    payload = {
        "success": True,
        "message": message,
        "data": data,
    }
    if meta is not None:
        payload["meta"] = meta
    return Response(payload, status=status_code)


def api_error(
    message="An error occurred",
    errors=None,
    status_code=status.HTTP_400_BAD_REQUEST,
    code="bad_request",
):
    """Return a standardized error JSON response."""
    payload = {
        "success": False,
        "message": message,
        "code": code,
        "errors": errors,
    }
    return Response(payload, status=status_code)


def custom_exception_handler(exc, context):
    """Wrap DRF exceptions in the standard API error envelope."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    detail = response.data
    if isinstance(detail, dict) and "detail" in detail:
        message = str(detail["detail"])
        errors = None
    elif isinstance(detail, list):
        message = str(detail[0]) if detail else "Request failed"
        errors = detail
    else:
        message = "Validation or request error"
        errors = detail

    code = getattr(exc, "default_code", "error")
    response.data = {
        "success": False,
        "message": message,
        "code": str(code),
        "errors": errors,
    }
    return response
