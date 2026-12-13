import pytest

from catalog.models import Offer
from pricing.models import PurchaseTerms
from tests.conftest import make_part


@pytest.mark.django_db
def test_part_detail_returns_part_and_winning_offer(client, merchants):
    a, b = merchants
    part = make_part("display-x", 11900, a, priority=1)
    Offer.objects.create(
        part=part,
        merchant=b,
        merchant_sku="B-1",
        stock_qty=3,
        condition="refurbished",
        quality_grade=5,
        priority=5,
    )
    res = client.get("/api/v1/parts/display-x/")
    assert res.status_code == 200
    body = res.json()
    assert body["slug"] == "display-x"
    assert body["sale_price_gross_cents"] == 11900
    assert body["offer"]["condition"] == "refurbished"
    assert body["offer"]["quality_grade"] == 5
    assert body["offer"]["in_stock"] is True
    # Merchant identity and purchase data never reach the storefront.
    assert "merchant" not in body["offer"]


@pytest.mark.django_db
def test_part_detail_without_stock_has_no_offer(client, merchants):
    make_part("leer", 1000, merchants[0], stock=0)
    body = client.get("/api/v1/parts/leer/").json()
    assert body["offer"] is None


@pytest.mark.django_db
def test_unknown_part_is_404(client):
    assert client.get("/api/v1/parts/gibt-es-nicht/").status_code == 404


@pytest.mark.django_db
def test_part_without_purchase_terms_shows_no_offer(client, merchants):
    make_part("ohne-konditionen", 1000, merchants[0])
    PurchaseTerms.objects.filter(merchant=merchants[0]).delete()
    assert client.get("/api/v1/parts/ohne-konditionen/").json()["offer"] is None
