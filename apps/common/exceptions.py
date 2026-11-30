from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    AuthenticationFailed,
    MethodNotAllowed,
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler


class DomainError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def _extract_message(data, fallback: str) -> str:
    if isinstance(data, dict):
        if "detail" in data and isinstance(data["detail"], str):
            return data["detail"]
        for val in data.values():
            if isinstance(val, list) and val and isinstance(val[0], str):
                return val[0]
            if isinstance(val, str):
                return val
    if isinstance(data, list) and data and isinstance(data[0], str):
        return data[0]
    return fallback


def custom_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        payload = {"code": exc.code, "message": exc.message}
        if exc.details is not None:
            payload["details"] = exc.details
        return Response({"error": payload}, status=exc.status_code)

    if isinstance(exc, DjangoValidationError):
        details = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        return Response(
            {
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": _extract_message(details, "Validation error."),
                    "details": details,
                }
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    response = exception_handler(exc, context)
    if response is None:
        return None

    code = "API_ERROR"
    fallback_msg = "Request failed."
    include_details = False

    if isinstance(exc, ValidationError):
        code = "VALIDATION_ERROR"
        fallback_msg = "Invalid input."
        include_details = True
    elif isinstance(exc, NotAuthenticated):
        code = "AUTHENTICATION_REQUIRED"
        fallback_msg = "Authentication credentials were not provided."
    elif isinstance(exc, AuthenticationFailed):
        code = "AUTHENTICATION_FAILED"
        fallback_msg = "Invalid authentication credentials."
    elif isinstance(exc, PermissionDenied):
        code = "PERMISSION_DENIED"
        fallback_msg = "You do not have permission to perform this action."
    elif isinstance(exc, (Http404, NotFound)):
        code = "NOT_FOUND"
        fallback_msg = "Requested resource was not found."
    elif isinstance(exc, MethodNotAllowed):
        code = "METHOD_NOT_ALLOWED"
        fallback_msg = "Method not allowed."
    elif isinstance(exc, Throttled):
        code = "RATE_LIMIT_EXCEEDED"
        fallback_msg = "Request was throttled."

    error_obj = {
        "code": code,
        "message": _extract_message(response.data, fallback_msg),
    }
    if include_details:
        error_obj["details"] = response.data

    response.data = {"error": error_obj}
    return response
