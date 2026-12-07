"""Maps every error to an RFC 7807 problem+json response (PLAN §4.5).

Messages come from our own exceptions and never include provider URLs or keys.
"""

from __future__ import annotations

from typing import Any

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from routecast.application.errors import TripNotFoundError
from routecast.domain.trip import InvalidTripError
from routecast.ports import NoRouteFoundError, ProviderError, ProviderUnavailableError

PROBLEM_CONTENT_TYPE = "application/problem+json"
RETRY_AFTER_S = 30


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    match exc:
        case InvalidTripError():
            errors = {field: [message] for field, message in exc.errors.items()}
            return _problem(400, "validation-error", "Invalid trip request", errors=errors)
        case TripNotFoundError():
            return _problem(404, "trip-not-found", "Trip not found")
        case NoRouteFoundError():
            return _problem(422, "no-route", "No route found", detail=str(exc))
        case ProviderUnavailableError():
            unavailable = _problem(
                503,
                "provider-unavailable",
                "A data provider is temporarily unavailable",
                detail=f"{exc} Please try again shortly.",
            )
            unavailable["Retry-After"] = str(RETRY_AFTER_S)
            return unavailable
        case ProviderError():
            return _problem(502, "provider-error", "A data provider returned an error", str(exc))

    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # unexpected error: let Django log it and return a 500
    if isinstance(exc, exceptions.ValidationError):
        return _problem(400, "validation-error", "Invalid request", errors=response.data)
    detail = response.data.get("detail", "") if isinstance(response.data, dict) else ""
    problem = _problem(response.status_code, _slug(exc), str(detail) or "Request failed")
    for header in ("Retry-After", "Allow", "WWW-Authenticate"):
        if header in response:
            problem[header] = response[header]
    return problem


def _problem(
    code: int,
    type_: str,
    title: str,
    detail: str | None = None,
    errors: Any = None,
) -> Response:
    body: dict[str, Any] = {"type": type_, "title": title, "status": code}
    if detail:
        body["detail"] = detail
    if errors is not None:
        body["errors"] = errors
    return Response(body, status=code, content_type=PROBLEM_CONTENT_TYPE)


def _slug(exc: Exception) -> str:
    if isinstance(exc, exceptions.Throttled):
        return "throttled"
    if isinstance(exc, exceptions.NotFound):
        return "not-found"
    if isinstance(exc, exceptions.MethodNotAllowed):
        return "method-not-allowed"
    if isinstance(exc, exceptions.ParseError):
        return "malformed-request"
    return (
        "request-error"
        if getattr(exc, "status_code", 500) < status.HTTP_500_INTERNAL_SERVER_ERROR
        else "server-error"
    )
