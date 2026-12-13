from dataclasses import dataclass

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from catalog.models import Offer, Part

from .models import PurchaseTerms
from .money import apply_basis_points, split_gross


class NoPurchaseTerms(Exception):
    pass


@dataclass(frozen=True)
class Resolution:
    unit_cents: int
    terms_id: int
    rule_ref: str


def resolve_purchase_price(merchant, part, *, on=None):
    """Purchase price per unit. Part-specific terms win over the merchant default."""
    on = on or timezone.localdate()
    valid = PurchaseTerms.objects.filter(_valid_on(on), merchant=merchant)
    terms = valid.filter(part=part).first() or valid.filter(part__isnull=True).first()
    if terms is None:
        raise NoPurchaseTerms(f"No purchase terms for merchant {merchant.pk}, part {part.pk}")
    if terms.kind == PurchaseTerms.Kind.PERCENT:
        net, _vat = split_gross(part.sale_price_gross_cents, part.vat_rate_bp)
        unit = apply_basis_points(net, terms.value)
    else:
        unit = terms.value
    return Resolution(unit, terms.pk, f"terms:{terms.pk}:{terms.kind}:{terms.value}")


def select_offer(part, qty, *, on=None):
    """Pick the offer to sell `qty` of `part`, with its purchase price.

    Only active offers with enough stock and valid purchase terms qualify.
    Highest priority wins; ties go to the lowest purchase price, then the oldest offer.
    Returns (offer, resolution) or None. See docs/adr/0005-offer-selection.md.
    """
    offers = Offer.objects.filter(
        part=part, active=True, merchant__active=True, stock_qty__gte=qty
    ).select_related("merchant", "part")
    candidates = []
    for offer in offers:
        try:
            res = resolve_purchase_price(offer.merchant, part, on=on)
        except NoPurchaseTerms:
            continue
        candidates.append((-offer.priority, res.unit_cents, offer.pk, offer, res))
    if not candidates:
        return None
    *_, offer, res = min(candidates, key=lambda c: c[:3])
    return offer, res


def _valid_on(on):
    return Q(valid_from__lte=on) & (Q(valid_to__isnull=True) | Q(valid_to__gte=on))


def sellable_parts(*, on=None, qty=1):
    """Active parts that select_offer() could sell today, as one database query.

    Must stay equivalent to select_offer(); a test compares both for every part.
    """
    on = on or timezone.localdate()
    terms = PurchaseTerms.objects.filter(_valid_on(on), merchant=OuterRef("merchant")).filter(
        Q(part__isnull=True) | Q(part=OuterRef("part"))
    )
    offers = Offer.objects.filter(
        part=OuterRef("pk"), active=True, merchant__active=True, stock_qty__gte=qty
    ).filter(Exists(terms))
    return Part.objects.filter(active=True).filter(Exists(offers))
