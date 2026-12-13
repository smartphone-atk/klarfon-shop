import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django_otp.plugins.otp_totp.models import TOTPDevice

from content.models import LegalPage, LegalPageVersion
from invoicing.models import SellerProfile
from ops.preflight import run_checks

STAGING = {
    "DEBUG": False,
    "STOREFRONT_URL": "https://staging.klarfon.de",
    "PUBLIC_API_URL": "https://staging-api.klarfon.de",
    "STRIPE_SECRET_KEY": "sk_test_abc",
    "STRIPE_WEBHOOK_SECRET": "whsec_abc",
    "STRIPE_API_BASE": "",
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "DEFAULT_FROM_EMAIL": "Klarfon Staging <staging@klarfon.de>",
    "TEAM_ALERT_EMAIL": "team@klarfon.de",
    "S3_BUCKET": "klarfon-staging-files",
    "S3_ACCESS_KEY_ID": "key",
    "S3_SECRET_ACCESS_KEY": "secret",
    "ADMIN_URL": "verwaltung-7f3k/",
    "ADMIN_REQUIRE_2FA": True,
    "SENTRY_DSN": "https://key@o1.ingest.de.sentry.io/1",
    "BACKUP_BUCKET": "",
    "BACKUP_AGE_RECIPIENT": "",
}
PRODUCTION = {
    **STAGING,
    "STOREFRONT_URL": "https://klarfon.de",
    "PUBLIC_API_URL": "https://api.klarfon.de",
    "STRIPE_SECRET_KEY": "sk_live_abc",
    "DEFAULT_FROM_EMAIL": "Klarfon <service@klarfon.de>",
    "S3_BUCKET": "klarfon-files",
    "BACKUP_BUCKET": "klarfon-backups",
    "BACKUP_AGE_RECIPIENT": "age1qqqq",
}


@pytest.fixture
def ready(two_parts, tmp_path, settings):
    settings.MEDIA_ROOT = str(tmp_path)
    SellerProfile.objects.create(
        pk=1,
        legal_name="Klarfon GmbH",
        street="Straße 1",
        postal_code="10115",
        city="Berlin",
        vat_id="DE123456789",
        email="rechnung@klarfon.de",
    )
    for slug in LegalPage.Slug.values:
        page = LegalPage.objects.get_or_create(slug=slug)[0]
        if not page.versions.exists():
            LegalPageVersion.objects.create(page=page, title=slug, body="Text")
    admin = get_user_model().objects.create_superuser("chef", "chef@klarfon.de", "x")
    TOTPDevice.objects.create(user=admin, name="App", confirmed=True)
    # Real merchant addresses, not the demo ones.
    for merchant in {o.merchant for part in two_parts for o in part.offers.all()}:
        merchant.contact_email = f"m{merchant.pk}@haendler.de"
        merchant.save()


def levels(results):
    return {r.name: r.level for r in results}


def failing(results):
    return sorted(r.name for r in results if r.level == "fail")


@pytest.mark.django_db
def test_a_ready_staging_passes(ready):
    with override_settings(**STAGING):
        results = run_checks("staging")
    assert failing(results) == []
    assert levels(results)["storage"] == "ok"


@pytest.mark.django_db
def test_a_ready_production_passes(ready):
    with override_settings(**PRODUCTION):
        assert failing(run_checks("production")) == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "target, key",
    [("staging", "sk_live_abc"), ("production", "sk_test_abc"), ("staging", "")],
)
def test_the_stripe_key_must_match_the_environment(ready, target, key):
    base = STAGING if target == "staging" else PRODUCTION
    with override_settings(**{**base, "STRIPE_SECRET_KEY": key}):
        assert "stripe_key" in failing(run_checks(target))


@pytest.mark.django_db
def test_the_e2e_stripe_stand_in_is_never_allowed(ready):
    with override_settings(**{**STAGING, "STRIPE_API_BASE": "http://localhost:12111"}):
        assert "stripe_key" in failing(run_checks("staging"))


@pytest.mark.django_db
def test_a_missing_webhook_secret_fails(ready):
    with override_settings(**{**STAGING, "STRIPE_WEBHOOK_SECRET": ""}):
        assert "stripe_webhook" in failing(run_checks("staging"))


@pytest.mark.django_db
def test_console_email_is_a_warning_on_staging_and_a_failure_on_production(ready):
    console = "django.core.mail.backends.console.EmailBackend"
    with override_settings(**{**STAGING, "EMAIL_BACKEND": console}):
        assert levels(run_checks("staging"))["email"] == "warn"
    with override_settings(**{**PRODUCTION, "EMAIL_BACKEND": console}):
        assert "email" in failing(run_checks("production"))


@pytest.mark.django_db
def test_the_placeholder_sender_fails(ready):
    sender = "Klarfon <auftraege@klarfon.invalid>"
    with override_settings(**{**STAGING, "DEFAULT_FROM_EMAIL": sender}):
        assert "email" in failing(run_checks("staging"))


@pytest.mark.django_db
def test_without_object_storage_files_would_be_lost(ready):
    with override_settings(**{**STAGING, "S3_BUCKET": ""}):
        assert "storage" in failing(run_checks("staging"))


@pytest.mark.django_db
def test_a_storage_error_fails_with_its_reason(ready, monkeypatch):
    from django.core.files.storage import default_storage

    def broken(*args, **kwargs):
        raise OSError("access denied")

    monkeypatch.setattr(default_storage, "save", broken)
    with override_settings(**STAGING):
        result = next(r for r in run_checks("staging") if r.name == "storage")
    assert result.level == "fail"
    assert "access denied" in result.message


@pytest.mark.django_db
def test_the_storage_check_leaves_no_file_behind(ready, tmp_path):
    with override_settings(**STAGING):
        run_checks("staging")
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


@pytest.mark.django_db
def test_the_default_admin_url_and_missing_2fa_fail(ready):
    with override_settings(**{**STAGING, "ADMIN_URL": "admin/"}):
        assert "admin" in failing(run_checks("staging"))
    with override_settings(**{**STAGING, "ADMIN_REQUIRE_2FA": False}):
        assert "admin" in failing(run_checks("staging"))
    TOTPDevice.objects.all().delete()
    with override_settings(**STAGING):
        assert "admin" in failing(run_checks("staging"))


@pytest.mark.django_db
def test_backups_are_needed_on_production_only(ready):
    with override_settings(**{**PRODUCTION, "BACKUP_AGE_RECIPIENT": ""}):
        assert "backups" in failing(run_checks("production"))
    with override_settings(**STAGING):
        assert "backups" not in levels(run_checks("staging"))


@pytest.mark.django_db
def test_an_incomplete_seller_profile_fails(ready):
    SellerProfile.objects.filter(pk=1).update(vat_id="")
    with override_settings(**STAGING):
        assert "seller" in failing(run_checks("staging"))


@pytest.mark.django_db
def test_demo_data_is_fine_on_staging_but_not_on_production(ready):
    SellerProfile.objects.filter(pk=1).update(legal_name="Klarfon (Beispieldaten)")
    with override_settings(**STAGING):
        assert "seller" not in failing(run_checks("staging"))
    with override_settings(**PRODUCTION):
        assert "seller" in failing(run_checks("production"))


@pytest.mark.django_db
def test_demo_merchants_fail_on_production(ready):
    from catalog.models import Merchant

    Merchant.objects.filter(pk=Merchant.objects.first().pk).update(contact_email="x@example.com")
    with override_settings(**PRODUCTION):
        assert "merchants" in failing(run_checks("production"))


@pytest.mark.django_db
def test_a_missing_required_legal_text_fails(ready):
    # Versions are never deleted; a text that only takes effect later is not in force.
    LegalPageVersion.objects.filter(page__slug="agb").update(effective_from="2999-01-01T00:00:00Z")
    with override_settings(**STAGING):
        result = next(r for r in run_checks("staging") if r.name == "legal")
    assert result.level == "fail"
    assert "agb" in result.message


@pytest.mark.django_db
def test_a_merchant_without_purchase_terms_is_a_warning(ready):
    from pricing.models import PurchaseTerms

    PurchaseTerms.objects.filter(merchant__name="Haendler B").delete()
    with override_settings(**STAGING):
        result = next(r for r in run_checks("staging") if r.name == "merchants")
    assert result.level == "warn"
    assert "Haendler B" in result.message


@pytest.mark.django_db
def test_nothing_to_sell_fails(ready):
    from catalog.models import Offer

    Offer.objects.update(stock_qty=0)
    with override_settings(**STAGING):
        assert "catalogue" in failing(run_checks("staging"))


@pytest.mark.django_db
def test_the_command_prints_each_check_and_fails_on_errors(ready, capsys):
    with override_settings(**STAGING):
        call_command("preflight", "--for", "staging")
    out = capsys.readouterr().out
    assert "OK" in out and "stripe_key" in out
    with (
        override_settings(**{**STAGING, "STRIPE_WEBHOOK_SECRET": ""}),
        pytest.raises(CommandError, match="1 failed"),
    ):
        call_command("preflight", "--for", "staging")


@pytest.mark.django_db
def test_the_output_never_shows_secrets(ready, capsys):
    with (
        override_settings(**{**STAGING, "STRIPE_SECRET_KEY": "sk_live_SECRETVALUE"}),
        pytest.raises(CommandError),
    ):
        call_command("preflight", "--for", "staging")
    assert "SECRETVALUE" not in capsys.readouterr().out
