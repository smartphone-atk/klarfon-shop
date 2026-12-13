import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from catalog.models import Offer
from tests.conftest import make_part


def offer_for(merchants, condition, **extra):
    part = make_part(f"teil-{condition}-{len(extra)}", 1000, merchants[0])
    part.offers.all().delete()
    return Offer(
        part=part,
        merchant=merchants[1],
        merchant_sku="SKU",
        stock_qty=1,
        condition=condition,
        quality_grade=3,
        **extra,
    )


@pytest.mark.django_db
@pytest.mark.parametrize("condition", ["original", "aftermarket", "refurbished"])
def test_every_offer_gets_24_months_unless_set(merchants, condition):
    offer = offer_for(merchants, condition)
    offer.save()
    assert offer.warranty_months == 24


@pytest.mark.django_db
@pytest.mark.parametrize("condition", ["original", "aftermarket"])
def test_new_goods_never_get_less_than_24_months(merchants, condition):
    offer = offer_for(merchants, condition, warranty_months=12)
    with pytest.raises(ValidationError) as err:
        offer.full_clean()
    assert "warranty_months" in err.value.message_dict
    with pytest.raises(IntegrityError), transaction.atomic():
        offer.save()


@pytest.mark.django_db
def test_used_parts_may_have_12_months_but_not_less(merchants):
    offer = offer_for(merchants, "refurbished", warranty_months=12)
    offer.full_clean()
    offer.save()
    offer.warranty_months = 6
    with pytest.raises(ValidationError):
        offer.full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        offer.save()


@pytest.mark.django_db
def test_longer_warranty_is_allowed(merchants):
    offer = offer_for(merchants, "aftermarket", warranty_months=36)
    offer.full_clean()
    offer.save()
