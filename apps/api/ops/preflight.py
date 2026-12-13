"""Checks before a staging rehearsal or a launch (ADR 0024).

Read-only apart from one tiny file written to, read from and deleted in the file
storage. Never prints a secret: only whether it is set and what kind it is.
"""

import contextlib
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

TARGETS = ("staging", "production")
CONSOLE_BACKENDS = ("console", "locmem", "dummy", "filebased")
# Without these texts the shop must not take orders. The others are info pages.
REQUIRED_LEGAL = {
    "impressum",
    "agb",
    "widerruf",
    "datenschutz",
    "versand-und-zahlung",
    "qualitaetsbewertung",
}
DEMO_EMAIL_ENDINGS = ("@example.com", ".invalid")


@dataclass(frozen=True)
class Result:
    name: str
    level: str  # "ok", "warn" or "fail"
    message: str


def _ok(name, message):
    return Result(name, "ok", message)


def _warn(name, message):
    return Result(name, "warn", message)


def _fail(name, message):
    return Result(name, "fail", message)


def _strict(target, name, message):
    """A gap staging can live with, production cannot."""
    return _fail(name, message) if target == "production" else _warn(name, message)


def _is_demo_email(address):
    return address.strip().rstrip(">").lower().endswith(DEMO_EMAIL_ENDINGS)


def check_debug(target):
    if settings.DEBUG:
        return _fail("debug", "DEBUG is on. Use config.settings.prod.")
    return _ok("debug", "DEBUG is off.")


def check_urls(target):
    plain = [
        name
        for name in ("STOREFRONT_URL", "PUBLIC_API_URL")
        if not getattr(settings, name).startswith("https://")
    ]
    if plain:
        return _fail("urls", f"Not https: {', '.join(plain)}.")
    return _ok("urls", f"Shop {settings.STOREFRONT_URL}, API {settings.PUBLIC_API_URL}.")


def check_stripe_key(target):
    key = settings.STRIPE_SECRET_KEY
    if settings.STRIPE_API_BASE:
        return _fail("stripe_key", "STRIPE_API_BASE is set (end-to-end tests only). Remove it.")
    if not key:
        return _fail("stripe_key", "STRIPE_SECRET_KEY is empty.")
    mode = "live" if key.startswith(("sk_live_", "rk_live_")) else None
    mode = mode or ("test" if key.startswith(("sk_test_", "rk_test_")) else None)
    if mode is None:
        return _fail("stripe_key", "STRIPE_SECRET_KEY is not a Stripe secret or restricted key.")
    wanted = "live" if target == "production" else "test"
    if mode != wanted:
        return _fail("stripe_key", f"{target} needs a {wanted} key, this is a {mode} key.")
    return _ok("stripe_key", f"{mode} key.")


def check_stripe_webhook(target):
    if not settings.STRIPE_WEBHOOK_SECRET.startswith("whsec_"):
        return _fail(
            "stripe_webhook",
            "STRIPE_WEBHOOK_SECRET is missing or not a signing secret (whsec_...).",
        )
    return _ok("stripe_webhook", "Signing secret set. Events: see docs/deployment.md step 5.")


def check_email(target):
    if _is_demo_email(settings.DEFAULT_FROM_EMAIL):
        return _fail("email", f"Placeholder sender: {settings.DEFAULT_FROM_EMAIL}.")
    if not settings.TEAM_ALERT_EMAIL:
        return _strict(target, "email", "TEAM_ALERT_EMAIL is empty: alerts are only logged.")
    backend = settings.EMAIL_BACKEND.rsplit(".", 2)[-2]
    if backend in CONSOLE_BACKENDS:
        return _strict(target, "email", f"EMAIL_URL sends nothing ({backend}).")
    return _ok("email", f"Sender {settings.DEFAULT_FROM_EMAIL}, alerts to the team inbox.")


def check_storage(target):
    if not (settings.S3_BUCKET and settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY):
        return _fail(
            "storage",
            "S3_BUCKET or its keys are missing: invoices and photos would be lost on deploy.",
        )
    name = f"preflight/{uuid.uuid4().hex}.txt"
    saved = None
    try:
        saved = default_storage.save(name, ContentFile(b"preflight"))
        with default_storage.open(saved) as fh:
            if fh.read() != b"preflight":
                return _fail("storage", "The test file came back different.")
    except Exception as exc:  # any storage or network error is the answer here
        return _fail("storage", f"{type(exc).__name__}: {exc}"[:300])
    finally:
        if saved:  # a failed delete changes nothing about the result above
            with contextlib.suppress(Exception):
                default_storage.delete(saved)
    return _ok("storage", f"Wrote, read and deleted a test file in {settings.S3_BUCKET}.")


def check_admin(target):
    from django_otp.plugins.otp_totp.models import TOTPDevice

    if settings.ADMIN_URL.strip("/") == "admin":
        return _fail("admin", "ADMIN_URL is the default admin/. Choose a path only you know.")
    if not settings.ADMIN_REQUIRE_2FA:
        return _fail("admin", "ADMIN_REQUIRE_2FA is off.")
    admins = get_user_model().objects.filter(is_superuser=True, is_active=True)
    if not TOTPDevice.objects.filter(user__in=admins, confirmed=True).exists():
        return _fail("admin", "No superuser with two-factor login. Run setup_2fa (step 7).")
    return _ok("admin", "Hidden admin path, two-factor login on.")


def check_sentry(target):
    if not getattr(settings, "SENTRY_DSN", ""):
        return _strict(target, "sentry", "SENTRY_DSN is empty: errors are not reported.")
    return _ok("sentry", "Error reports on.")


def check_backups(target):
    if not settings.BACKUP_BUCKET:
        return _fail("backups", "BACKUP_BUCKET is empty.")
    if not settings.BACKUP_AGE_RECIPIENT.startswith("age1"):
        return _fail("backups", "BACKUP_AGE_RECIPIENT is not an age public key (age1...).")
    return _ok("backups", f"Nightly encrypted dumps to {settings.BACKUP_BUCKET}.")


def check_seller(target):
    from invoicing.models import SellerProfile

    seller = SellerProfile.objects.filter(pk=1).first()
    if seller is None or not seller.is_complete:
        return _fail(
            "seller",
            "Seller Profile incomplete (name, address, tax number or VAT ID): "
            "no invoices can be issued.",
        )
    if target == "production" and (
        "Beispieldaten" in seller.legal_name or _is_demo_email(seller.email)
    ):
        return _fail("seller", "Seller Profile still holds the demo data.")
    return _ok("seller", seller.legal_name)


def check_legal(target):
    from content.models import LegalPage

    pages = {p.slug: p for p in LegalPage.objects.all()}
    missing = [
        slug
        for slug in LegalPage.Slug.values
        if slug not in pages or pages[slug].current_version() is None
    ]
    required = sorted(set(missing) & REQUIRED_LEGAL)
    if required:
        return _fail("legal", f"No text in force: {', '.join(required)}.")
    if missing:
        return _warn("legal", f"Info pages without text: {', '.join(sorted(missing))}.")
    return _ok("legal", "All legal texts in force.")


def check_merchants(target):
    from django.db.models import Q
    from django.utils import timezone

    from catalog.models import Merchant
    from pricing.models import PurchaseTerms

    today = timezone.localdate()
    active = list(Merchant.objects.filter(active=True).order_by("name"))
    if not active:
        return _fail("merchants", "No active merchant.")
    if target == "production":
        demo = [m.name for m in active if _is_demo_email(m.contact_email)]
        if demo:
            return _fail("merchants", f"Demo addresses: {', '.join(demo)}.")
    with_terms = set(
        PurchaseTerms.objects.filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=today),
            part__isnull=True,
            valid_from__lte=today,
        ).values_list("merchant_id", flat=True)
    )
    without = [m.name for m in active if m.pk not in with_terms]
    if without:
        return _warn(
            "merchants",
            f"No default purchase price today (only part overrides sell): {', '.join(without)}.",
        )
    return _ok("merchants", f"{len(active)} active, all with a purchase price.")


def check_catalogue(target):
    from pricing.services import sellable_parts

    count = sellable_parts().count()
    if not count:
        return _fail("catalogue", "No part can be sold (stock, offer or purchase price missing).")
    return _ok("catalogue", f"{count} parts can be sold.")


def check_shipping(target):
    from orders.models import ShippingPolicy
    from pricing.money import format_eur

    policy = ShippingPolicy.objects.filter(pk=1).first()
    if policy is None or not policy.fee_cents:
        return _warn("shipping", "Shipping is free on every order (no fee set).")
    free = f", free from {format_eur(policy.free_from_cents)}" if policy.free_from_cents else ""
    return _ok("shipping", f"{format_eur(policy.fee_cents)} per order{free}.")


CHECKS = [
    check_debug,
    check_urls,
    check_stripe_key,
    check_stripe_webhook,
    check_email,
    check_storage,
    check_admin,
    check_sentry,
    check_backups,
    check_seller,
    check_legal,
    check_merchants,
    check_catalogue,
    check_shipping,
]
PRODUCTION_ONLY = {check_backups}  # staging has no cron jobs (render.yaml)


def run_checks(target):
    if target not in TARGETS:
        raise ValueError(f"target must be one of {TARGETS}")
    return [
        check(target) for check in CHECKS if target == "production" or check not in PRODUCTION_ONLY
    ]
