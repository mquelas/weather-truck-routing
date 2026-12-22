from datetime import datetime

from django.http import JsonResponse
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.views import exception_handler as default_handler

from . import geocoding
from .http import UpstreamError
from .service import PlanError, build_plan

INTERVALS = (10, 25, 50)


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=300)
    lat = serializers.FloatField(min_value=-90, max_value=90, required=False)
    lon = serializers.FloatField(min_value=-180, max_value=180, required=False)

    def validate(self, place):
        """Typed text without a picked suggestion resolves to the best match."""
        if "lat" not in place or "lon" not in place:
            matches = geocoding.search(place["label"])
            if not matches:
                raise serializers.ValidationError(f"No place found for “{place['label']}”.")
            return matches[0]
        return dict(place)


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.RegexField(r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")
    load_lb = serializers.IntegerField(min_value=0, max_value=80_000)
    interval_mi = serializers.ChoiceField(choices=INTERVALS)

    def validate_departure(self, value):
        try:
            return datetime.fromisoformat(value)
        except ValueError as exc:
            raise serializers.ValidationError("Enter a valid departure date and time.") from exc


class PlanView(APIView):
    def post(self, request):
        serializer = PlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response(
            build_plan(data["origin"], data["destination"], data["departure"], data["load_lb"], data["interval_mi"])
        )


class PlacesView(APIView):
    def get(self, request):
        query = request.query_params.get("q", "").strip()[:200]
        return Response(geocoding.search(query) if len(query) >= 3 else [])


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
    if isinstance(exc, UpstreamError):
        return Response({"error": str(exc)}, status=502)
    response = default_handler(exc, context)
    if response is not None:
        response.data = {"error": _first_message(response.data)}
    return response
