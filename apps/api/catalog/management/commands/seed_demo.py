import datetime as dt
import io

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from catalog.models import Brand, DeviceModel, Merchant, Offer, Part, PartImage, PartSpec
from content.models import LegalPage, LegalPageVersion
from invoicing.models import SellerProfile
from pricing.models import PurchaseTerms

DEVICES = {
    "apple": ("Apple", [("iphone-13", "iPhone 13"), ("iphone-14", "iPhone 14")]),
    "samsung": ("Samsung", [("galaxy-s22", "Galaxy S22")]),
}

PARTS = [
    # slug, title, part type, gross cents, merchant index, grade, condition, device slugs
    (
        "iphone-13-display-original",
        "Display (Original, ausgebaut) passend für iPhone 13",
        "display",
        17990,
        0,
        5,
        "refurbished",
        ["iphone-13"],
    ),
    (
        "iphone-13-display-soft-oled",
        "Display (Soft-OLED) passend für iPhone 13",
        "display",
        11990,
        1,
        4,
        "aftermarket",
        ["iphone-13"],
    ),
    (
        "iphone-13-display-incell",
        "Display (Incell) passend für iPhone 13",
        "display",
        8990,
        0,
        3,
        "aftermarket",
        ["iphone-13"],
    ),
    (
        "iphone-13-akkudeckel-schwarz",
        "Rückseite schwarz passend für iPhone 13 und 14",
        "back_cover",
        2490,
        1,
        4,
        "aftermarket",
        ["iphone-13", "iphone-14"],
    ),
    (
        "galaxy-s22-ladebuchse",
        "Ladebuchse-Flexkabel passend für Samsung Galaxy S22",
        "charging_port",
        1990,
        1,
        4,
        "refurbished",
        ["galaxy-s22"],
    ),
]


# Short names for the quality tiles and demo technical data (not checked values).
VARIANT_NAMES = {
    "iphone-13-display-original": "Original (ausgebaut)",
    "iphone-13-display-soft-oled": "Soft-OLED",
    "iphone-13-display-incell": "Incell LCD",
}
SPECS = {
    "iphone-13-display-original": {
        "Panel": "OLED (Original)",
        "Schwarz und Kontrast": "Wie Original",
        "Helligkeit und Farben": "Wie Original",
        "Stromverbrauch": "Wie Original",
    },
    "iphone-13-display-soft-oled": {
        "Panel": "Soft-OLED",
        "Schwarz und Kontrast": "Sehr gut",
        "Helligkeit und Farben": "Sehr nah am Original",
        "Stromverbrauch": "Niedrig",
    },
    "iphone-13-display-incell": {
        "Panel": "LCD (Incell)",
        "Schwarz und Kontrast": "Eingeschränkt",
        "Helligkeit und Farben": "Geringer",
        "Stromverbrauch": "Höher",
    },
}
# New goods: 24 months by law. Used parts: 12 months only with the customer's
# express, separate agreement (ADR 0019); demo data shows the shorter case.
WARRANTY_MONTHS = {"refurbished": 12, "original": 24, "aftermarket": 24}


class Command(BaseCommand):
    help = "Create demo brands, devices, merchants and parts (development only)."

    @transaction.atomic
    def handle(self, *args, **options):
        devices = {}
        for brand_slug, (brand_name, models) in DEVICES.items():
            brand, _ = Brand.objects.get_or_create(slug=brand_slug, defaults={"name": brand_name})
            for slug, name in models:
                devices[slug] = DeviceModel.objects.get_or_create(
                    brand=brand, slug=slug, defaults={"name": name}
                )[0]
        merchants = [
            Merchant.objects.get_or_create(name=name, defaults={"contact_email": email})[0]
            for name, email in [
                ("Demo-Händler Mitte", "mitte@example.com"),
                ("Demo-Händler Neukölln", "neukoelln@example.com"),
            ]
        ]
        for merchant in merchants:
            # Demo default: 60 % of the net sale price. Real values come from the contracts.
            if not merchant.purchase_terms.exists():
                PurchaseTerms.objects.create(
                    merchant=merchant,
                    kind=PurchaseTerms.Kind.PERCENT,
                    value=6000,
                    valid_from=dt.date(2026, 1, 1),
                    note="Demo-Kondition",
                )
        for slug, title, ptype, gross, m, grade, cond, device_slugs in PARTS:
            part, _ = Part.objects.update_or_create(
                slug=slug,
                defaults={
                    "title_de": title,
                    "variant_name_de": VARIANT_NAMES.get(slug, ""),
                    "part_type": ptype,
                    "sale_price_gross_cents": gross,
                    "vat_rate_bp": 1900,
                    "description_de": "Demo-Artikel für die lokale Entwicklung.",
                    "manufacturer_name": "Demo Hersteller GmbH",
                    "manufacturer_address": "Musterstraße 1, 10115 Berlin",
                    "safety_info_de": "Einbau nur durch fachkundige Personen.",
                },
            )
            part.devices.set([devices[s] for s in device_slugs])
            Offer.objects.update_or_create(
                part=part,
                merchant=merchants[m],
                defaults={
                    "merchant_sku": slug.upper()[:20],
                    "stock_qty": 10,
                    "condition": cond,
                    "quality_grade": grade,
                    "warranty_months": WARRANTY_MONTHS[cond],
                    "priority": 0,
                },
            )
            for position, (label, value) in enumerate(SPECS.get(slug, {}).items(), start=1):
                PartSpec.objects.update_or_create(
                    part=part,
                    label_de=label,
                    defaults={"value_de": value, "position": position},
                )
        for part in Part.objects.filter(slug__in=[p[0] for p in PARTS]):
            if not part.images.exists():
                PartImage.objects.create(
                    part=part,
                    image=ContentFile(_demo_png(part.title_de), name=f"{part.slug}.png"),
                    alt_de=part.title_de,
                )
        for slug, label in LegalPage.Slug.choices:
            page, _ = LegalPage.objects.get_or_create(slug=slug)
            if not page.versions.exists():
                LegalPageVersion.objects.create(
                    page=page,
                    title=label,
                    effective_from=timezone.now(),
                    body=f"## {label}\n\n[Platzhalter] Dieser Text wird durch die vom Anwalt "
                    "freigegebene Fassung ersetzt. Nicht so veröffentlichen.",
                )
        # Example company data so invoices work locally. Replace with the real data.
        SellerProfile.objects.get_or_create(
            pk=1,
            defaults={
                "legal_name": "Klarfon (Beispieldaten)",
                "street": "Beispielstraße 1",
                "postal_code": "10115",
                "city": "Berlin",
                "country": "DE",
                "tax_number": "00/000/00000",
                "email": "rechnung@klarfon.invalid",
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(PARTS)} parts, 2 merchants."))


def _demo_png(label):
    """A plain 800x800 placeholder picture for local development."""
    img = Image.new("RGB", (800, 800), (245, 246, 248))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 760, 760], outline=(11, 92, 173), width=6)
    draw.text((80, 380), "Demo-Bild", fill=(22, 24, 29))
    draw.text((80, 420), label[:60], fill=(91, 98, 112))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
