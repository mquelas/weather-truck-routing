"""Place search from Photon (OpenStreetMap data, allows autocomplete)."""

from django.conf import settings
from django.core.cache import cache

from .http import get_json


def search(query, limit=5):
    key = "geo:" + query.casefold().encode().hex()[:200]
    places = cache.get(key)
    if places is None:
        data = get_json(settings.PHOTON_URL, {"q": query, "limit": limit, "lang": "en"}, "place search", 10)
        places = []
        for feature in data.get("features", []):
            p = feature["properties"]
            lon, lat = feature["geometry"]["coordinates"]
            street = " ".join(x for x in (p.get("housenumber"), p.get("street")) if x)
            parts = [p.get("name"), street, p.get("city"), p.get("state"), p.get("country")]
            label = ", ".join(dict.fromkeys(x for x in parts if x))
            if label not in {place["label"] for place in places}:
                places.append({"label": label, "lat": lat, "lon": lon})
        cache.set(key, places, 24 * 3600)
    return places
