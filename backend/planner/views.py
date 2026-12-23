from datetime import datetime
from zoneinfo import available_timezones

from django.http import JsonResponse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.views import exception_handler as default_handler

from .http import UpstreamError
from .service import PlanError, build_plan, find_trip
from .weather import ForecastError

INTERVALS = (10, 25, 50)


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class TripSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.RegexField(r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")
    timezone = serializers.CharField(max_length=64)
    load_lb = serializers.IntegerField(min_value=0, max_value=80_000)
    interval_mi = serializers.ChoiceField(choices=INTERVALS)

    def validate_departure(self, value):
        try:
            return datetime.fromisoformat(value)
        except ValueError as exc:
            raise serializers.ValidationError("Enter a valid departure date and time.") from exc

    def validate_timezone(self, value):
        if value not in available_timezones():
            raise serializers.ValidationError("Unknown time zone.")
        return value


class PlanSerializer(serializers.Serializer):
    trip_id = serializers.CharField(max_length=64)
    time = serializers.ListField(child=serializers.IntegerField(), max_length=500)
    hourly = serializers.ListField(child=serializers.JSONField(), max_length=1000)


class TripView(APIView):
    """Step 1: find the routes and say which forecasts are needed."""

    def post(self, request):
        serializer = TripSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response(
            find_trip(
                dict(data["origin"]),
                dict(data["destination"]),
                data["departure"],
                data["timezone"],
                data["load_lb"],
                data["interval_mi"],
            )
        )


class PlanView(APIView):
    """Step 2: turn the forecasts into the plan."""

    def post(self, request):
        serializer = PlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(build_plan(**serializer.validated_data))


def health(request):
    return JsonResponse({"status": "ok"})


def _first_message(detail, field=None):
    if isinstance(detail, dict):
        key, value = next(iter(detail.items()))
        return _first_message(value, None if key == "non_field_errors" else key)
    if isinstance(detail, list):
        return _first_message(detail[0], field)
    return f"{field.replace('_', ' ').capitalize()}: {detail}" if field else str(detail)


def exception_handler(exc, context):
    """Every error reaches the client as {"error": "one readable sentence"}."""
    if isinstance(exc, PlanError):
        return Response({"error": str(exc)}, status=422)
    if isinstance(exc, ForecastError):
        return Response({"error": str(exc)}, status=400)
    if isinstance(exc, UpstreamError):
        return Response({"error": str(exc)}, status=502)
    response = default_handler(exc, context)
    if response is not None:
        response.data = {"error": _first_message(response.data)}
    return response
