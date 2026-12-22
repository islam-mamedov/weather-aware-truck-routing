"""One error shape for every failed request.

    {"error": {"code": "no_route", "message": "...", "fields": {...}}}

``fields`` is only present when the request itself was invalid.
"""

import logging
from typing import Any

from django.http import HttpRequest, JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from planner.places import PlaceSearchUnavailable
from planner.routing.base import NoRouteFound, RoutingError
from planner.weather.base import WeatherUnavailable

logger = logging.getLogger(__name__)


def exception_handler(error: Exception, context: dict[str, Any]) -> Response:
    if isinstance(error, NoRouteFound):
        return _error(status.HTTP_422_UNPROCESSABLE_ENTITY, "no_route", str(error))
    if isinstance(error, RoutingError):
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "routing_unavailable", str(error))
    if isinstance(error, WeatherUnavailable):
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "weather_unavailable", str(error))
    if isinstance(error, PlaceSearchUnavailable):
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "places_unavailable", str(error))

    response = drf_exception_handler(error, context)
    if response is None:
        logger.exception("Unhandled error in %s", context.get("view"), exc_info=error)
        return _error(
            status.HTTP_500_INTERNAL_SERVER_ERROR, "server_error", "Something went wrong."
        )

    if isinstance(error, exceptions.ValidationError):
        response.data = {
            "error": {
                "code": "invalid_request",
                "message": "Some details in the request are not valid.",
                "fields": response.data,
            }
        }
    elif isinstance(error, exceptions.APIException):
        response.data = {"error": {"code": error.default_code, "message": str(error.detail)}}
    else:  # Http404 and PermissionDenied, which the default handler also covers.
        response.data = {"error": {"code": "error", "message": str(response.data["detail"])}}
    return response


def _error(status_code: int, code: str, message: str) -> Response:
    return Response({"error": {"code": code, "message": message}}, status=status_code)


def not_found(request: HttpRequest, exception: Exception) -> JsonResponse:
    """Used for addresses that match no view, which never reach the handler above."""
    return JsonResponse({"error": {"code": "not_found", "message": "Not found."}}, status=404)
