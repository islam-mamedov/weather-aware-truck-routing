"""Middleware of the app's own."""

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse, JsonResponse

HEALTH_PATH = "/api/health/"


class HealthCheckMiddleware:
    """Answers the host's health check before the request's host name is checked.

    A hosting platform may probe the service by its internal address, which is
    not among the allowed host names. Without this, such a probe would be
    refused and a healthy service reported as down. The answer says nothing
    about the request, so it is safe to give to any caller.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if request.path == HEALTH_PATH and request.method in ("GET", "HEAD"):
            return JsonResponse({"status": "ok"})
        return self.get_response(request)
