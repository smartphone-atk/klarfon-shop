from io import StringIO
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.db.utils import OperationalError
from django.test import RequestFactory
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from merchants.ratelimit import client_ip
from payments.models import WebhookEvent
from tests.conftest import checkout_event, signed_event
from tests.test_webhook import order, post_webhook  # noqa: F401  (fixture)

PROXY = "proxy-secret-for-tests"


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()  # rate-limit counters


def req(**meta):
    return RequestFactory().get("/", REMOTE_ADDR="10.0.0.1", **meta)


# Client IP behind Render and the storefront proxy


def test_client_ip_defaults_to_remote_addr(settings):
    settings.TRUST_X_FORWARDED_FOR = False
    settings.PROXY_SECRET = PROXY
    assert client_ip(req(HTTP_X_FORWARDED_FOR="1.2.3.4")) == "10.0.0.1"


def test_client_ip_uses_last_forwarded_entry_when_trusted(settings):
    settings.TRUST_X_FORWARDED_FOR = True
    # The client may send its own header; the proxy appends the address it saw.
    assert client_ip(req(HTTP_X_FORWARDED_FOR="6.6.6.6, 5.5.5.5")) == "5.5.5.5"
    assert client_ip(req()) == "10.0.0.1"


def test_client_ip_from_storefront_needs_the_shared_secret(settings):
    settings.TRUST_X_FORWARDED_FOR = True
    settings.PROXY_SECRET = PROXY
    good = req(HTTP_X_KLARFON_CLIENT_IP="7.7.7.7", HTTP_X_KLARFON_PROXY_SECRET=PROXY)
    assert client_ip(good) == "7.7.7.7"
    forged = req(
        HTTP_X_KLARFON_CLIENT_IP="7.7.7.7",
        HTTP_X_KLARFON_PROXY_SECRET="guess",
        HTTP_X_FORWARDED_FOR="5.5.5.5",
    )
    assert client_ip(forged) == "5.5.5.5"


def test_client_ip_header_is_ignored_without_a_configured_secret(settings):
    settings.TRUST_X_FORWARDED_FOR = False
    settings.PROXY_SECRET = ""
    r = req(HTTP_X_KLARFON_CLIENT_IP="7.7.7.7", HTTP_X_KLARFON_PROXY_SECRET="")
    assert client_ip(r) == "10.0.0.1"


@pytest.mark.django_db
def test_rate_limit_counts_each_storefront_client_separately(client, settings):
    settings.PROXY_SECRET = PROXY
    settings.WITHDRAWAL_RATE = (1, 600)
    body = {"name": "Kunde", "email": "kunde@example.com"}

    def post(ip):
        return client.post(
            "/api/v1/widerruf/",
            body,
            content_type="application/json",
            HTTP_X_KLARFON_CLIENT_IP=ip,
            HTTP_X_KLARFON_PROXY_SECRET=PROXY,
        )

    assert post("1.1.1.1").status_code == 201
    assert post("1.1.1.1").status_code == 429
    assert post("2.2.2.2").status_code == 201


# Health check


@pytest.mark.django_db
def test_healthz_checks_the_database_and_ignores_the_host(client, settings):
    settings.ALLOWED_HOSTS = ["klarfon.example"]
    settings.SECURE_SSL_REDIRECT = True
    res = client.get("/healthz/", HTTP_HOST="10.1.2.3:8000")
    assert res.status_code == 200
    assert res.content == b"ok"


@pytest.mark.django_db
def test_healthz_reports_a_broken_database(client):
    with mock.patch("config.health.connection") as conn:
        conn.cursor.side_effect = OperationalError("down")
        res = client.get("/healthz/")
    assert res.status_code == 503


# Security headers


@pytest.mark.django_db
def test_admin_pages_carry_a_content_security_policy(client):
    res = client.get("/admin/login/")
    csp = res["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "object-src 'none'" in csp


# Admin: two-factor login and login rate limit


@pytest.fixture
def staff(db):
    return get_user_model().objects.create_superuser("chef", "c@example.com", "x-test-only")


def current_token(device):
    t = totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits)
    return f"{t:0{device.digits}d}"


@pytest.mark.django_db
def test_admin_without_2fa_requirement_works_as_before(client, staff, settings):
    settings.ADMIN_REQUIRE_2FA = False
    client.force_login(staff)
    assert client.get("/admin/").status_code == 200


@pytest.mark.django_db
def test_admin_requires_a_verified_device(client, staff, settings):
    settings.ADMIN_REQUIRE_2FA = True
    client.force_login(staff)  # password only
    res = client.get("/admin/")
    assert res.status_code == 302 and "/admin/login/" in res["Location"]


@pytest.mark.django_db
def test_admin_login_with_password_and_totp_code(client, staff, settings):
    settings.ADMIN_REQUIRE_2FA = True
    device = TOTPDevice.objects.create(user=staff, name="Telefon", confirmed=True)
    form = {
        "username": "chef",
        "password": "x-test-only",
        "otp_device": device.persistent_id,
        "next": "/admin/",
    }
    wrong = client.post("/admin/login/", {**form, "otp_token": "000000"})
    assert wrong.status_code == 200  # form shown again
    assert client.get("/admin/").status_code == 302
    device.refresh_from_db()
    device.throttling_failure_count = 0
    device.throttling_failure_timestamp = None
    device.save()
    ok = client.post("/admin/login/", {**form, "otp_token": current_token(device)})
    assert ok.status_code == 302
    assert client.get("/admin/").status_code == 200


@pytest.mark.django_db
def test_admin_login_attempts_are_rate_limited(client, staff, settings):
    settings.ADMIN_LOGIN_RATE = (3, 600)
    for _ in range(3):
        res = client.post("/admin/login/", {"username": "chef", "password": "falsch"})
        assert res.status_code == 200
    res = client.post("/admin/login/", {"username": "chef", "password": "x-test-only"})
    assert res.status_code == 429
    assert client.get("/admin/login/").status_code == 200  # viewing is not counted


@pytest.mark.django_db
def test_setup_2fa_creates_a_confirmed_device_and_prints_the_setup_link(staff):
    out = StringIO()
    call_command("setup_2fa", "chef", "--no-qr", stdout=out)
    device = TOTPDevice.objects.get(user=staff)
    assert device.confirmed
    assert "otpauth://totp/" in out.getvalue()


@pytest.mark.django_db
def test_setup_2fa_replaces_an_old_device(staff):
    call_command("setup_2fa", "chef", "--no-qr", stdout=StringIO())
    call_command("setup_2fa", "chef", "--no-qr", stdout=StringIO())
    assert TOTPDevice.objects.filter(user=staff).count() == 1


# Webhook alerts


@pytest.mark.django_db
def test_amount_mismatch_alerts_the_team(
    client,
    order,  # noqa: F811
    webhook_secret,
    settings,
    django_capture_on_commit_callbacks,
):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    payload, header = signed_event(checkout_event("evt_1", order, amount_total=1))
    with django_capture_on_commit_callbacks(execute=True):
        assert post_webhook(client, payload, header).status_code == 200
    alerts = [m for m in mail.outbox if m.to == ["team@klarfon.example"]]
    assert len(alerts) == 1
    assert order.number in alerts[0].subject
    assert "kunde@example.com" not in alerts[0].body


@pytest.mark.django_db
def test_processing_error_alerts_and_lets_stripe_retry(
    client,
    order,  # noqa: F811
    webhook_secret,
    settings,
    django_capture_on_commit_callbacks,
):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    payload, header = signed_event(checkout_event("evt_1", order))
    with (
        mock.patch("payments.webhooks._dispatch", side_effect=RuntimeError("boom")),
        django_capture_on_commit_callbacks(execute=True),
    ):
        assert post_webhook(client, payload, header).status_code == 500
    assert WebhookEvent.objects.count() == 0  # not marked as handled: the retry runs again
    assert any("evt_1" in m.body for m in mail.outbox if m.to == ["team@klarfon.example"])


@pytest.mark.django_db
def test_admin_login_picks_the_only_device_itself(client, staff, settings):
    settings.ADMIN_REQUIRE_2FA = True
    device = TOTPDevice.objects.create(user=staff, name="Telefon", confirmed=True)
    other = get_user_model().objects.create_user("andere", "a@example.com", "x-test-only")
    TOTPDevice.objects.create(user=other, name="Fremd", confirmed=True)
    res = client.post(
        "/admin/login/",
        {"username": "chef", "password": "x-test-only", "otp_token": current_token(device)},
    )
    assert res.status_code == 302
    assert client.get("/admin/").status_code == 200


@pytest.mark.django_db
def test_admin_login_with_two_devices_still_asks_which_one(client, staff, settings):
    settings.ADMIN_REQUIRE_2FA = True
    device = TOTPDevice.objects.create(user=staff, name="Telefon", confirmed=True)
    TOTPDevice.objects.create(user=staff, name="Tablet", confirmed=True)
    res = client.post(
        "/admin/login/",
        {"username": "chef", "password": "x-test-only", "otp_token": current_token(device)},
    )
    assert res.status_code == 200
    assert client.get("/admin/").status_code == 302


def test_merchant_pages_load_css_from_a_file_so_the_csp_allows_it():
    from django.template.loader import render_to_string

    html = render_to_string("merchants/expired.html")
    assert "<style" not in html and " style=" not in html
    assert 'rel="stylesheet"' in html and "merchants/merchant" in html
