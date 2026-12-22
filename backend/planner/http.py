"""Shared HTTP helper for third-party APIs."""

import time

import requests
from django.conf import settings


class UpstreamError(Exception):
    """A third-party API failed. The message is safe to show to the user."""


def get_json(url, params, service, timeout=30):
    for wait in (1.5, 3, None):
        try:
            response = requests.get(
                url, params=params, timeout=timeout, headers={"User-Agent": settings.HTTP_USER_AGENT}
            )
        except requests.RequestException as exc:
            raise UpstreamError(f"The {service} service did not respond. Please try again.") from exc
        # The free servers ask for about one request a second, so back off briefly.
        if response.status_code != 429 or wait is None:
            break
        time.sleep(wait)
    if response.status_code == 429:
        raise UpstreamError(f"The {service} service is rate limited. Wait a minute and try again.")
    if not response.ok:
        raise UpstreamError(f"The {service} service rejected the request.")
    try:
        return response.json()
    except ValueError as exc:
        raise UpstreamError(f"The {service} service returned an invalid response.") from exc
