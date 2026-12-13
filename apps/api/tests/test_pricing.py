import datetime as dt

import pytest
from django.db import IntegrityError, transaction

from catalog.models import Merchant, Offer
from pricing.models import PurchaseTerms
from pricing.services import NoPurchaseTerms, resolve_purchase_price, select_offer
from tests.conftest import LONG_AGO, make_part

TODAY = dt.date(2026, 10, 27)
PERCENT, FIXED = PurchaseTerms.Kind.PERCENT, PurchaseTerms.Kind.FIXED


@pytest.fixture
def merchant(db):
    return Merchant.objects.create(name="Haendler C", contact_email="c@example.com")


@pytest.fixture
def part(merchants):
    # 119.00 gross at 19 % = 100.00 net
    return make_part("display-p", 11900, merchants[0])


def terms(merchant, part=None, kind=PERCENT, value=6000, start=LONG_AGO, end=None):
    return PurchaseTerms.objects.create(
        merchant=merchant, part=part, kind=kind, value=value, valid_from=start, valid_to=end
    )


@pytest.mark.django_db
def test_percent_applies_to_net_unit_price(merchant, part):
    terms(merchant, value=6000)
    res = resolve_purchase_price(merchant, part, on=TODAY)
    assert res.unit_cents == 6000


@pytest.mark.django_db
def test_percent_rounds_half_up_to_a_cent(merchant, merchants):
    small = make_part("kleinteil", 100, merchants[0])  # net 84 cents
    terms(merchant, value=3333)  # 84 * 0.3333 = 27.997
    assert resolve_purchase_price(merchant, small, on=TODAY).unit_cents == 28
    half = make_part("halb", 119, merchants[0])  # net 100 cents
    PurchaseTerms.objects.filter(merchant=merchant).delete()
    terms(merchant, value=50)  # 100 * 0.005 = 0.5
    assert resolve_purchase_price(merchant, half, on=TODAY).unit_cents == 1


@pytest.mark.django_db
def test_fixed_amount_ignores_sale_price(merchant, part):
    terms(merchant, kind=FIXED, value=4321)
    assert resolve_purchase_price(merchant, part, on=TODAY).unit_cents == 4321


@pytest.mark.django_db
def test_part_specific_terms_beat_merchant_default(merchant, part):
    default = terms(merchant, value=6000)
    special = terms(merchant, part=part, kind=FIXED, value=5000)
    res = resolve_purchase_price(merchant, part, on=TODAY)
    assert res.unit_cents == 5000
    assert res.terms_id == special.pk != default.pk


@pytest.mark.django_db
def test_terms_of_other_merchants_are_ignored(merchant, part, merchants):
    terms(merchants[1], part=part, kind=FIXED, value=1)
    terms(merchant, value=6000)
    assert resolve_purchase_price(merchant, part, on=TODAY).unit_cents == 6000


@pytest.mark.django_db
def test_validity_dates_are_inclusive(merchant, part):
    terms(merchant, start=dt.date(2026, 10, 1), end=dt.date(2026, 10, 27), value=6000)
    terms(merchant, start=dt.date(2026, 10, 28), value=7000)
    assert resolve_purchase_price(merchant, part, on=dt.date(2026, 10, 1)).unit_cents == 6000
    assert resolve_purchase_price(merchant, part, on=dt.date(2026, 10, 27)).unit_cents == 6000
    assert resolve_purchase_price(merchant, part, on=dt.date(2026, 10, 28)).unit_cents == 7000
    with pytest.raises(NoPurchaseTerms):
        resolve_purchase_price(merchant, part, on=dt.date(2026, 9, 30))


@pytest.mark.django_db
def test_expired_part_terms_fall_back_to_default(merchant, part):
    terms(merchant, value=6000)
    terms(merchant, part=part, kind=FIXED, value=5000, end=dt.date(2026, 1, 1))
    assert resolve_purchase_price(merchant, part, on=TODAY).unit_cents == 6000


@pytest.mark.django_db
def test_no_terms_raises(merchant, part):
    with pytest.raises(NoPurchaseTerms):
        resolve_purchase_price(merchant, part, on=TODAY)


@pytest.mark.django_db
def test_rule_reference_describes_the_terms(merchant, part):
    t = terms(merchant, value=6000)
    assert resolve_purchase_price(merchant, part, on=TODAY).rule_ref == f"terms:{t.pk}:percent:6000"


@pytest.mark.django_db
@pytest.mark.parametrize("with_part", [False, True])
def test_overlapping_terms_are_rejected_by_the_database(merchant, part, with_part):
    p = part if with_part else None
    terms(merchant, part=p, start=dt.date(2026, 1, 1), end=dt.date(2026, 6, 30))
    with pytest.raises(IntegrityError), transaction.atomic():
        terms(merchant, part=p, start=dt.date(2026, 6, 30))
    with pytest.raises(IntegrityError), transaction.atomic():
        terms(merchant, part=p, start=dt.date(2025, 1, 1))  # open end overlaps


@pytest.mark.django_db
def test_adjacent_and_layered_terms_are_allowed(merchant, part):
    terms(merchant, start=dt.date(2026, 1, 1), end=dt.date(2026, 6, 30))
    terms(merchant, start=dt.date(2026, 7, 1))
    terms(merchant, part=part, start=dt.date(2026, 1, 1))  # part rule over a default
    assert PurchaseTerms.objects.filter(merchant=merchant).count() == 3


@pytest.mark.django_db
@pytest.mark.parametrize(
    "kwargs",
    [
        {"kind": PERCENT, "value": 10001},
        {"start": dt.date(2026, 2, 1), "end": dt.date(2026, 1, 31)},
    ],
)
def test_invalid_terms_are_rejected(merchant, kwargs):
    with pytest.raises(IntegrityError), transaction.atomic():
        terms(merchant, **kwargs)


@pytest.mark.django_db
def test_select_offer_skips_offers_without_terms(merchant, part):
    # merchant C has no terms; merchant A (from the part fixture) has.
    Offer.objects.create(
        part=part,
        merchant=merchant,
        merchant_sku="C",
        stock_qty=5,
        condition="aftermarket",
        quality_grade=5,
        priority=99,
    )
    offer, res = select_offer(part, 1, on=TODAY)
    assert offer.merchant.name == "Haendler A"
    assert res.unit_cents == 6000


@pytest.mark.django_db
def test_select_offer_returns_none_when_nothing_is_sellable(merchant, merchants):
    p = make_part("ohne", 1000, merchants[0])
    PurchaseTerms.objects.filter(merchant=merchants[0]).delete()
    assert select_offer(p, 1, on=TODAY) is None


@pytest.mark.django_db
def test_priority_beats_purchase_price(merchants, part):
    a, b = merchants
    Offer.objects.filter(part=part).update(priority=1)
    Offer.objects.create(
        part=part,
        merchant=b,
        merchant_sku="B",
        stock_qty=5,
        condition="aftermarket",
        quality_grade=4,
        priority=5,
    )
    terms(b, part=part, kind=FIXED, value=9000)  # dearer, but higher priority
    offer, res = select_offer(part, 1, on=TODAY)
    assert offer.merchant == b and res.unit_cents == 9000


@pytest.mark.django_db
def test_equal_priority_picks_lowest_purchase_price(merchants, part):
    a, b = merchants
    Offer.objects.create(
        part=part,
        merchant=b,
        merchant_sku="B",
        stock_qty=5,
        condition="aftermarket",
        quality_grade=4,
        priority=0,
    )
    terms(b, part=part, kind=FIXED, value=5500)  # A pays 6000
    offer, res = select_offer(part, 1, on=TODAY)
    assert offer.merchant == b and res.unit_cents == 5500
