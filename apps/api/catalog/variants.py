"""Quality variants and related parts for the product page (ADR 0018)."""

from pricing.services import sellable_parts

RELATED_LIMIT = 4


def _device_ids(part):
    return frozenset(d.pk for d in part.devices.all())


def quality_variants(part):
    """Sellable parts of the same type for exactly the same devices, the part itself
    included (only if it can be bought). Each keeps its own page."""
    if not sellable_parts().filter(pk=part.pk).exists():
        return []
    devices = _device_ids(part)
    if not devices:
        return [part]
    candidates = (
        sellable_parts()
        .filter(part_type=part.part_type, devices__in=devices)
        .distinct()
        .prefetch_related("devices", "specs")
    )
    return [p for p in candidates if _device_ids(p) == devices]


def related_parts(part, exclude):
    """Other sellable parts for one of the same devices, cheapest first."""
    return (
        sellable_parts()
        .filter(devices__in=part.devices.all())
        .exclude(pk__in=[p.pk for p in exclude] + [part.pk])
        .distinct()
        .order_by("sale_price_gross_cents", "pk")[:RELATED_LIMIT]
    )
