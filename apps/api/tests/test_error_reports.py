import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from config.sentry import scrub_event


def test_reports_lose_query_strings_cookies_and_bodies():
    event = {
        "request": {
            "url": "https://api.klarfon.de/api/v1/orders/K-1/?code=geheim",
            "query_string": "code=geheim",
            "cookies": {"klarfon_cart": "x"},
            "data": {"email": "kunde@example.com"},
            "headers": {
                "Cookie": "a=b",
                "Referer": "https://klarfon.de/x?code=geheim",
                "Accept": "*/*",
            },
        },
        "transaction": "/api/v1/orders/K-1/?code=geheim",
    }
    out = scrub_event(event, {})
    assert out["request"] == {
        "url": "https://api.klarfon.de/api/v1/orders/K-1/",
        "headers": {"Accept": "*/*"},
    }
    assert out["transaction"] == "/api/v1/orders/K-1/"
    assert "geheim" not in repr(out)


class Capture(Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)


@pytest.mark.django_db
def test_a_real_django_error_report_carries_no_access_code(client, monkeypatch):
    from config import sentry as cfg

    transport = Capture()
    cfg.init(dsn="https://pub@o1.ingest.de.sentry.io/1", environment="test", transport=transport)
    try:
        monkeypatch.setattr(
            "orders.views.GuestOrderView.get",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        client.raise_request_exception = False
        # Built at runtime: reports include source lines, so the literal must not be here.
        secret = "-".join(["acc", "ess", "777"])
        res = client.get(f"/api/v1/orders/K-2026-0001/?code={secret}", HTTP_COOKIE=f"cart={secret}")
        assert res.status_code == 500
        sentry_sdk.flush()
    finally:
        sentry_sdk.get_client().close()
    dumped = b"".join(e.serialize() for e in transport.envelopes)
    assert b"RuntimeError" in dumped
    assert secret.encode() not in dumped
