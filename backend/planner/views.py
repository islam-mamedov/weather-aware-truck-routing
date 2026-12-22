from rest_framework.decorators import api_view, throttle_classes
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from planner import providers
from planner.heatmap import build_heatmap
from planner.plan import build_plan
from planner.presenters import heatmap_to_json, places_to_json, plan_to_json
from planner.serializers import PlaceSearchSerializer, PlanRequestSerializer, TripSerializer


class PlanThrottle(AnonRateThrottle):
    """Each plan spends routing and weather quota, so one address gets a modest rate."""

    scope = "plan"


class HeatmapThrottle(AnonRateThrottle):
    """The heatmap spends more weather quota than a plan does."""

    scope = "heatmap"


class PlacesThrottle(AnonRateThrottle):
    scope = "places"


@api_view(["GET"])
def health(request: Request) -> Response:
    """Liveness probe for the frontend and the hosting platform."""
    return Response({"status": "ok"})


@api_view(["GET"])
@throttle_classes([PlacesThrottle])
def places(request: Request) -> Response:
    """Places matching the text typed so far, for the origin and destination boxes."""
    query = PlaceSearchSerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return Response(places_to_json(providers.search_places(query.validated_data["q"])))


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan(request: Request) -> Response:
    """Route options for a trip, each with checkpoint weather, risk and a ranking."""
    trip = PlanRequestSerializer(data=request.data)
    trip.is_valid(raise_exception=True)
    details = trip.validated_data
    origin = (details["origin"]["lat"], details["origin"]["lon"])
    destination = (details["destination"]["lat"], details["destination"]["lon"])

    options = providers.route_options(origin, destination, details["load_lb"], details["departure"])
    result = build_plan(
        options,
        providers.weather(),
        departure=details["departure"],
        load_lb=details["load_lb"],
        interval_miles=details.get("interval_miles"),
    )
    return Response(plan_to_json(result))


@api_view(["POST"])
@throttle_classes([HeatmapThrottle])
def heatmap(request: Request) -> Response:
    """Weather risk on a grid around a trip's routes, for each of the next 48 hours.

    Takes the same trip as the plan, so the routes come from the answer stored
    when the plan was made and are not requested again.
    """
    trip = TripSerializer(data=request.data)
    trip.is_valid(raise_exception=True)
    details = trip.validated_data
    origin = (details["origin"]["lat"], details["origin"]["lon"])
    destination = (details["destination"]["lat"], details["destination"]["lon"])

    options = providers.route_options(origin, destination, details["load_lb"], details["departure"])
    result = build_heatmap(
        options.routes,
        providers.weather(),
        departure=details["departure"],
        load_lb=details["load_lb"],
    )
    return Response(heatmap_to_json(result))
