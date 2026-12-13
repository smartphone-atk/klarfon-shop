from django.db import connection
from django.http import HttpResponse


class HealthCheckMiddleware:
    """Answers /healthz/ before host checks and HTTPS redirects: Render probes it over
    the internal network with its own Host header (ADR 0014)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != "/healthz/":
            return self.get_response(request)
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            return HttpResponse("database unavailable", status=503, content_type="text/plain")
        return HttpResponse("ok", content_type="text/plain")
