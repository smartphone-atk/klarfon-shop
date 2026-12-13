"""Catalogue import from a CSV file (ADR 0020).

One row = one part and its offer from one merchant. Every row is checked first; the
file is saved only when no row has an error, in one transaction, with an audit
entry per changed part and offer.
"""

import csv
import io
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.text import slugify

from audit.services import record, snapshot
from pricing.money import parse_euros

from .models import Brand, DeviceModel, Merchant, Offer, Part, PartSpec, PartType

REQUIRED = [
    "titel",
    "teiletyp",
    "marke",
    "geraete",
    "preis",
    "haendler",
    "haendler_artikelnr",
    "bestand",
    "zustand",
    "bewertung",
]
OPTIONAL = [
    "slug",
    "kurzname",
    "mwst",
    "ean",
    "beschreibung",
    "hersteller",
    "hersteller_adresse",
    "eu_kontakt",
    "sicherheit",
    "gewaehrleistung_monate",
]
SPEC_PREFIX = "daten:"
DEFAULT_VAT_PERCENT = "19"

CONDITIONS = {
    **{c.value: c.value for c in Offer.Condition},
    **{c.label.lower(): c.value for c in Offer.Condition},
    "aufbereitet": Offer.Condition.REFURBISHED,  # the storefront's word
}
PART_TYPES = {
    **{t.value: t.value for t in PartType},
    **{t.label.lower(): t.value for t in PartType},
}


@dataclass
class RowError:
    line: int
    column: str
    message: str


@dataclass
class ImportResult:
    errors: list = field(default_factory=list)
    created: int = 0
    updated: int = 0


@dataclass
class _Row:
    line: int
    part: dict
    offer: dict
    brand: str
    devices: list
    specs: dict


def _read(fileobj):
    text = fileobj.read()
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig")
    text = text.lstrip("﻿")
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=";,\t")
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ";"
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    reader.fieldnames = [(name or "").strip() for name in reader.fieldnames or []]
    return reader


def _int(value, column, errors, line, *, minimum=0, maximum=None):
    try:
        number = int(value.strip())
    except ValueError:
        errors.append(RowError(line, column, "Ganze Zahl erwartet."))
        return None
    if number < minimum or (maximum is not None and number > maximum):
        limit = f"{minimum} bis {maximum}" if maximum is not None else f"mindestens {minimum}"
        errors.append(RowError(line, column, f"Erlaubt: {limit}."))
        return None
    return number


def _parse_row(line, raw, merchants, errors):
    cell = {k: (v or "").strip() for k, v in raw.items() if k}
    before = len(errors)

    part_type = PART_TYPES.get(cell["teiletyp"].lower())
    if part_type is None:
        errors.append(RowError(line, "teiletyp", f"Unbekannte Art: {cell['teiletyp']!r}."))
    condition = CONDITIONS.get(cell["zustand"].lower())
    if condition is None:
        errors.append(RowError(line, "zustand", f"Unbekannter Zustand: {cell['zustand']!r}."))
    merchant = merchants.get(cell["haendler"].lower())
    if merchant is None:
        errors.append(RowError(line, "haendler", f"Händler nicht gefunden: {cell['haendler']!r}."))
    try:
        price = parse_euros(cell["preis"])
    except ValueError as exc:
        errors.append(RowError(line, "preis", str(exc)))
        price = None
    vat_percent = _int(cell.get("mwst") or DEFAULT_VAT_PERCENT, "mwst", errors, line, maximum=100)
    stock = _int(cell["bestand"], "bestand", errors, line)
    grade = _int(cell["bewertung"], "bewertung", errors, line, minimum=1, maximum=5)
    warranty = None
    if cell.get("gewaehrleistung_monate"):
        warranty = _int(cell["gewaehrleistung_monate"], "gewaehrleistung_monate", errors, line)
    devices = [d.strip() for d in cell["geraete"].split("|") if d.strip()]
    if not cell["marke"]:
        errors.append(RowError(line, "marke", "Pflichtfeld."))
    if not devices:
        errors.append(RowError(line, "geraete", "Mindestens ein Gerät."))
    if not cell["titel"]:
        errors.append(RowError(line, "titel", "Pflichtfeld."))
    slug = cell.get("slug") or slugify(cell["titel"])
    if len(errors) > before:
        return None

    offer = {
        "merchant": merchant,
        "merchant_sku": cell["haendler_artikelnr"],
        "stock_qty": stock,
        "condition": condition,
        "quality_grade": grade,
    }
    if warranty is not None:
        offer["warranty_months"] = warranty
    part = {
        "slug": slug,
        "title_de": cell["titel"],
        "part_type": part_type,
        "variant_name_de": cell.get("kurzname", ""),
        "sale_price_gross_cents": price,
        "vat_rate_bp": vat_percent * 100,
    }
    for column, name in [
        ("ean", "ean"),
        ("beschreibung", "description_de"),
        ("hersteller", "manufacturer_name"),
        ("hersteller_adresse", "manufacturer_address"),
        ("eu_kontakt", "eu_contact"),
        ("sicherheit", "safety_info_de"),
    ]:
        if column in cell:
            part[name] = cell[column]
    specs = {
        k[len(SPEC_PREFIX) :].strip(): v
        for k, v in cell.items()
        if k.lower().startswith(SPEC_PREFIX)
    }
    return _Row(line, part, offer, cell["marke"], devices, specs)


def _validate(row, errors):
    """Run the model checks (GTIN, legal minimum warranty, …) without saving."""
    existing = Part.objects.filter(slug=row.part["slug"]).first()
    part = existing or Part()
    for name, value in row.part.items():
        setattr(part, name, value)
    columns = {"ean": "ean", "slug": "slug", "title_de": "titel", "variant_name_de": "kurzname"}
    try:
        part.full_clean(validate_unique=False)
    except ValidationError as exc:
        for name, messages in exc.message_dict.items():
            errors.append(RowError(row.line, columns.get(name, name), " ".join(messages)))
    offer = Offer(part=part, **row.offer)
    try:
        offer.full_clean(exclude=["part"], validate_unique=False)
    except ValidationError as exc:
        names = {"warranty_months": "gewaehrleistung_monate", "merchant_sku": "haendler_artikelnr"}
        for name, messages in exc.message_dict.items():
            errors.append(RowError(row.line, names.get(name, name), " ".join(messages)))
    return existing is not None


PART_FIELDS = [f.name for f in Part._meta.concrete_fields]


def _part_snapshot(part):
    data = snapshot(part, fields=PART_FIELDS)
    data["devices"] = sorted(
        f"{d.brand.name} {d.name}" for d in part.devices.select_related("brand")
    )
    return data


def _save(row, actor):
    part = Part.objects.filter(slug=row.part["slug"]).first()
    before = _part_snapshot(part) if part else None
    if part is None:
        part = Part(**row.part)
    else:
        for name, value in row.part.items():
            setattr(part, name, value)
    part.save()
    brand = Brand.objects.filter(name__iexact=row.brand).first() or Brand.objects.create(
        name=row.brand, slug=slugify(row.brand)
    )
    devices = []
    for name in row.devices:
        device = DeviceModel.objects.filter(brand=brand, name__iexact=name).first()
        devices.append(
            device or DeviceModel.objects.create(brand=brand, name=name, slug=slugify(name))
        )
    part.devices.set(devices)
    record("part.import", part, before=before, after=_part_snapshot(part), actor=actor)

    offer = Offer.objects.filter(part=part, merchant=row.offer["merchant"]).first()
    offer_before = snapshot(offer) if offer else None
    offer = offer or Offer(part=part)
    for name, value in row.offer.items():
        setattr(offer, name, value)
    offer.save()
    record("offer.import", offer, before=offer_before, after=snapshot(offer), actor=actor)

    for position, (label, value) in enumerate(row.specs.items(), start=1):
        if value:
            PartSpec.objects.update_or_create(
                part=part, label_de=label, defaults={"value_de": value, "position": position}
            )
        else:
            PartSpec.objects.filter(part=part, label_de=label).delete()


def import_catalogue(fileobj, *, commit, actor=None):
    """Check every row; with commit=True and no errors, save all rows together."""
    result = ImportResult()
    reader = _read(fileobj)
    missing = [c for c in REQUIRED if c not in reader.fieldnames]
    if missing:
        result.errors.append(
            RowError(1, ", ".join(missing), "Spalten fehlen: " + ", ".join(missing))
        )
        return result
    merchants = {m.name.lower(): m for m in Merchant.objects.filter(active=True)}
    rows, slugs = [], set()
    for line, raw in enumerate(reader, start=2):
        parsed = _parse_row(line, raw, merchants, result.errors)
        if parsed is None:
            continue
        key = (parsed.part["slug"], parsed.offer["merchant"].pk)
        if key in slugs:
            result.errors.append(
                RowError(line, "slug", "Teil und Händler stehen doppelt in der Datei.")
            )
            continue
        slugs.add(key)
        if _validate(parsed, result.errors):
            result.updated += 1
        else:
            result.created += 1
        rows.append(parsed)
    if result.errors or not commit:
        return result
    with transaction.atomic():
        for parsed in rows:
            _save(parsed, actor)
    return result


TEMPLATE_EXAMPLE = {
    "slug": "iphone-13-display-soft-oled",
    "titel": "Display (Soft-OLED) passend für iPhone 13",
    "teiletyp": "Display",
    "marke": "Apple",
    "geraete": "iPhone 13",
    "kurzname": "Soft-OLED",
    "preis": "119,90",
    "mwst": "19",
    "ean": "",
    "beschreibung": "",
    "hersteller": "",
    "hersteller_adresse": "",
    "eu_kontakt": "",
    "sicherheit": "Einbau nur durch fachkundige Personen.",
    "haendler": "Name wie im Admin",
    "haendler_artikelnr": "ABC-123",
    "bestand": "5",
    "zustand": "Nachbau",
    "bewertung": "4",
    "gewaehrleistung_monate": "24",
    "daten: Panel": "Soft-OLED",
    "daten: Helligkeit und Farben": "Sehr nah am Original",
}


def template_csv():
    """An empty import file with every column and one example row (semicolons, for
    Excel in German), with a BOM so Excel reads the umlauts."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(TEMPLATE_EXAMPLE.keys())
    writer.writerow(TEMPLATE_EXAMPLE.values())
    return "\ufeff" + out.getvalue()
