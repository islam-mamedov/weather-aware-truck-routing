"""Checks on what the browser sends."""

from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework import serializers

from planner.domain.checkpoints import INTERVAL_CHOICES_MILES

# The forecast for hours already gone is of no use, but "now" is a minute old
# by the time the request arrives, and a driver may plan a trip just started.
MAX_DEPARTURE_AGE = timedelta(hours=1)
# Forecasts further out are too uncertain to plan a route on.
MAX_DEPARTURE_AHEAD = timedelta(days=7)
MAX_LOAD_LB = 100_000
MIN_PLACE_TEXT_LENGTH = 2
MAX_PLACE_TEXT_LENGTH = 200


class ZonedDateTimeField(serializers.DateTimeField):
    """A date and time that states its time zone, so it cannot be misread."""

    def enforce_timezone(self, value: datetime) -> datetime:
        if timezone.is_naive(value):
            raise serializers.ValidationError(
                "Include a time zone, for example 2026-12-23T06:00:00-07:00."
            )
        return value


class PointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class TripSerializer(serializers.Serializer):
    """What defines a trip: where from, where to, when, and how heavy."""

    origin = PointSerializer()
    destination = PointSerializer()
    departure = ZonedDateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)

    def validate_departure(self, value: datetime) -> datetime:
        now = timezone.now()
        if value < now - MAX_DEPARTURE_AGE:
            raise serializers.ValidationError("The departure time is in the past.")
        if value > now + MAX_DEPARTURE_AHEAD:
            raise serializers.ValidationError(
                "The departure time can be at most 7 days from now; forecasts do not reach further."
            )
        return value


class PlanRequestSerializer(TripSerializer):
    interval_miles = serializers.ChoiceField(
        choices=INTERVAL_CHOICES_MILES, required=False, allow_null=True
    )


class PlaceSearchSerializer(serializers.Serializer):
    q = serializers.CharField(
        min_length=MIN_PLACE_TEXT_LENGTH, max_length=MAX_PLACE_TEXT_LENGTH, trim_whitespace=True
    )
