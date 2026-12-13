from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.utils.crypto import constant_time_compare


def client_ip(request):
    """The real client address behind Render's proxy and the storefront proxy (ADR 0012)."""
    secret = settings.PROXY_SECRET
    sent = request.headers.get("X-Klarfon-Proxy-Secret", "")
    if secret and constant_time_compare(sent, secret):
        forwarded = request.headers.get("X-Klarfon-Client-IP", "").strip()
        if forwarded:
            return forwarded
    if settings.TRUST_X_FORWARDED_FOR:
        # Render appends the address it saw; anything before it came from the client.
        last = request.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
        if last:
            return last
    return request.META.get("REMOTE_ADDR", "")


def _hit(name, request, limit, window):
    key = f"ratelimit:{name}:{client_ip(request)}"
    if cache.add(key, 1, timeout=window):
        return 1
    try:
        return cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.add(key, 1, timeout=window)
        return 1


def over_limit(setting, name, request):
    """Count one attempt; True once settings.<setting> = (count, seconds) is exceeded."""
    count, window = getattr(settings, setting)
    return _hit(name, request, count, window) > count


def limit(setting, name, json=False):
    """Fixed-window limit per client IP; settings.<setting> = (count, seconds)."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if over_limit(setting, name, request):
                if json:
                    return JsonResponse({"detail": "Zu viele Anfragen."}, status=429)
                return HttpResponse("Zu viele Anfragen. Bitte kurz warten.", status=429)
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


rate_limited = limit("MERCHANT_LINK_RATE", "merchant-link")
