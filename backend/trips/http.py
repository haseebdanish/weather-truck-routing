# All calls to outside APIs go through fetch_json.

import hashlib
import json

import requests
from django.core.cache import cache

HEADERS = {"User-Agent": "weather-aware-truck-routing/1.0"}
TIMEOUT_SECONDS = 25


class UpstreamError(Exception):
    """An outside API failed. The message is shown to the user."""


def fetch_json(service, url, params=None, body=None, cache_seconds=900):
    """Call an API and return its JSON. Sends a POST if there is a body, otherwise a GET."""
    # Same request = same key. The text can be very long, so it is hashed to make it short.
    request_text = json.dumps([url, params, body])
    cache_key = hashlib.sha256(request_text.encode()).hexdigest()

    saved_data = cache.get(cache_key)
    if saved_data is not None:
        return saved_data

    try:
        if body:
            response = requests.post(url, json=body, headers=HEADERS, timeout=TIMEOUT_SECONDS)
        else:
            response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT_SECONDS)
    except requests.RequestException:
        raise UpstreamError(f"The {service} service could not be reached. Try again shortly.")

    if response.status_code == 429:
        raise UpstreamError(f"The {service} service is getting too many requests. Wait a minute and try again.")
    if not response.ok:
        raise UpstreamError(f"The {service} service could not answer this request.")

    try:
        data = response.json()
    except ValueError:
        raise UpstreamError(f"The {service} service sent back something we could not read.")

    cache.set(cache_key, data, cache_seconds)
    return data
