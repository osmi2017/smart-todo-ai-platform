import json
import requests
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

CURRENCY_API_URL = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies.json"
REDIS_KEY = "currencies_list"
REDIS_CACHE_TTL = 86400  # 24 hours


def get_redis_client():
    try:
        import redis
        redis_url = getattr(settings, "CELERY_BROKER_URL", None) or getattr(settings, "REDIS_URL", None)
        if not redis_url:
            redis_url = "redis://redis:6379/0"
        return redis.from_url(redis_url, decode_responses=True)
    except Exception:
        return None


def get_currency_catalog():
    """Return (catalog, error). Catalog maps lowercase codes to names."""
    redis_client = get_redis_client()
    if redis_client:
        cached = redis_client.get(REDIS_KEY)
        if cached:
            return json.loads(cached), None

    try:
        resp = requests.get(CURRENCY_API_URL, timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        if redis_client:
            fallback = redis_client.get(REDIS_KEY)
            if fallback:
                return json.loads(fallback), None
        return None, str(exc)

    if redis_client:
        redis_client.setex(REDIS_KEY, REDIS_CACHE_TTL, json.dumps(data))

    return data, None


class CurrencyListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        data, error = get_currency_catalog()
        if data is None:
            return Response(
                {"error": "Impossible de récupérer les devises", "detail": error},
                status=502,
            )
        return Response(data)
