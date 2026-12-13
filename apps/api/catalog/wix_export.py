"""Catalogue export for the Wix Stores CSV import, new product catalog (ADR 0029).

Column names and rules from support.wix.com "Importing Products from Another
eCommerce Platform" (new catalog), read 2026-11-09: one PRODUCT row per product and
one MEDIA row per image (public URL), fieldType and TRUE/FALSE case sensitive,
name max 80 characters, sku and barcode max 40, inventory a number or OUT_OF_STOCK,
comma-separated. Do not add, remove or rename columns: Wix rejects the file.
"""

import csv
import io

from catalog.gtin import is_valid_gtin
from catalog.models import Offer, Part, PartType
from pricing.money import format_amount
from pricing.services import select_offer

COLUMNS = [
    "handle",
    "fieldType",
    "name",
    "visible",
    "plainDescription",
    "categorySlugs",
    "primaryCategorySlug",
    "media",
    "mediaAltText",
    "ribbon",
    "brand",
    "price",
    "strikethroughPrice",
    "baseUnit",
    "baseUnitMeasurement",
    "totalUnits",
    "totalUnitsMeasurement",
    "cost",
    "inventory",
    "preOrderEnabled",
    "preOrderMessage",
    "preOrderLimit",
    "sku",
    "barcode",
    "weight",
    "packageLength",
    "packageWidth",
    "packageHeight",
    "packageUnit",
    "productOptionName[1]",
    "productOptionType[1]",
    "productOptionChoices[1]",
    "modifierName[1]",
    "modifierType[1]",
    "modifierCharLimit[1]",
    "modifierMandatory[1]",
    "modifierDescription[1]",
]
NAME_MAX = 80
BRAND_MAX = 50
CODE_MAX = 40
DESCRIPTION_MAX = 16000
QUALITY_LABEL = "Klarfon-Qualitätsbewertung (eigene Einschätzung)"


def _cut(text, limit):
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _euros(cents):
    """Wix wants a plain number with a dot: 119.90."""
    return format_amount(cents).replace(".", "").replace(",", ".")


def _sellable_stock(part):
    """Units the shop can sell: active offers of active merchants with stock."""
    offers = Offer.objects.filter(part=part, active=True, merchant__active=True, stock_qty__gt=0)
    return sum(o.stock_qty for o in offers)


def _description(part, offer):
    devices = [f"{d.brand.name} {d.name}" for d in part.devices.all()]
    lines = [part.description_de.strip()] if part.description_de.strip() else []
    if devices:
        lines.append("Passend für: " + ", ".join(devices))
    specs = [f"{s.label_de}: {s.value_de}" for s in part.specs.all()]
    if specs:
        lines += ["", "Technische Daten:", *specs]
    if offer is not None:
        lines += [
            "",
            f"Zustand: {offer.get_condition_display()}",
            f"Gewährleistung: {offer.warranty_months} Monate",
            f"{QUALITY_LABEL}: {offer.quality_grade} von 5",
        ]
    maker = ", ".join(p for p in [part.manufacturer_name, part.manufacturer_address] if p)
    if maker:
        lines += ["", f"Hersteller: {maker}"]
    if part.eu_contact:
        lines.append(f"Verantwortliche Person in der EU: {part.eu_contact}")
    if part.safety_info_de:
        lines.append(f"Sicherheitshinweise: {part.safety_info_de}")
    return _cut("\n".join(lines), DESCRIPTION_MAX)


def _product_row(part):
    selected = select_offer(part, 1)
    offer, purchase = selected if selected else (None, None)
    stock = _sellable_stock(part) if selected else 0
    devices = list(part.devices.all())
    categories = [f"{d.brand.name} {d.name}" for d in devices]
    categories.append(PartType(part.part_type).label)
    return {
        "handle": part.slug,
        "fieldType": "PRODUCT",
        "name": _cut(part.title_de, NAME_MAX),
        "visible": "TRUE",
        "plainDescription": _description(part, offer),
        "categorySlugs": ";".join(categories),
        "primaryCategorySlug": categories[0],
        # The device brand: the shop's brand navigation is built from it (ADR 0030).
        # The manufacturer is in the description, with the other GPSR data.
        "brand": _cut(devices[0].brand.name, BRAND_MAX) if devices else "",
        "price": _euros(part.sale_price_gross_cents),
        "cost": _euros(purchase.unit_cents) if purchase else "",
        "inventory": str(stock) if stock else "OUT_OF_STOCK",
        "sku": f"KF-{part.pk}",
        "barcode": part.ean if is_valid_gtin(part.ean) and len(part.ean) <= CODE_MAX else "",
    }


def wix_rows(*, media=True):
    parts = (
        Part.objects.filter(active=True)
        .prefetch_related("devices__brand", "specs", "images")
        .order_by("slug")
    )
    for part in parts:
        yield _product_row(part)
        for image in part.images.all() if media else ():
            yield {
                "handle": part.slug,
                "fieldType": "MEDIA",
                "media": image.image.url,
                "mediaAltText": image.alt_de,
            }


def wix_csv(*, media=True):
    """media=False leaves the photos out: Wix fetches each image from its URL, so
    they only import once our media URLs are public (deployed API or S3)."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=COLUMNS, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(wix_rows(media=media))
    return buf.getvalue()
