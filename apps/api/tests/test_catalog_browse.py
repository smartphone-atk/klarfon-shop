import pytest
from django.core.exceptions import ValidationError

from catalog.models import Brand, DeviceModel, Merchant, Offer, Part, PartSlugAlias
from pricing.models import PurchaseTerms
from pricing.services import select_offer, sellable_parts
from tests.conftest import make_part


@pytest.fixture
def devices(db):
    apple = Brand.objects.create(name="Apple", slug="apple")
    samsung = Brand.objects.create(name="Samsung", slug="samsung")
    Brand.objects.create(name="Nokia", slug="nokia")  # no parts
    return {
        "ip13": DeviceModel.objects.create(brand=apple, name="iPhone 13", slug="iphone-13"),
        "ip14": DeviceModel.objects.create(brand=apple, name="iPhone 14", slug="iphone-14"),
        "s22": DeviceModel.objects.create(brand=samsung, name="Galaxy S22", slug="galaxy-s22"),
    }


@pytest.fixture
def catalog(merchants, devices):
    a, _ = merchants
    d13 = make_part("ip13-display", 8990, a)
    d13.devices.set([devices["ip13"]])
    deckel = make_part("ip13-14-deckel", 2490, a)
    deckel.part_type = "back_cover"
    deckel.save()
    deckel.devices.set([devices["ip13"], devices["ip14"]])
    s22 = make_part("s22-display", 12990, a)
    s22.devices.set([devices["s22"]])
    empty = make_part("ip13-leer", 1000, a, stock=0)
    empty.devices.set([devices["ip13"]])
    return {"d13": d13, "deckel": deckel, "s22": s22, "empty": empty}


def slugs(res):
    return sorted(item["slug"] for item in res.json()["results"])


@pytest.mark.django_db
def test_list_contains_only_sellable_parts(client, catalog):
    assert slugs(client.get("/api/v1/parts/")) == ["ip13-14-deckel", "ip13-display", "s22-display"]


@pytest.mark.django_db
def test_list_hides_parts_without_terms_or_with_inactive_merchant(client, catalog, merchants):
    other = Merchant.objects.create(name="Haendler C", contact_email="c@example.com")
    lonely = make_part("ohne-konditionen", 1000, other)  # C has no terms
    lonely.devices.set(catalog["d13"].devices.all())
    hidden = make_part("inaktiv", 1000, merchants[1])
    Merchant.objects.filter(pk=merchants[1].pk).update(active=False)
    off = make_part("abgeschaltet", 1000, merchants[0])
    Part.objects.filter(pk=off.pk).update(active=False)
    listed = slugs(client.get("/api/v1/parts/"))
    assert "ohne-konditionen" not in listed
    assert hidden.slug not in listed
    assert off.slug not in listed


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query,expected",
    [
        ("brand=apple", ["ip13-14-deckel", "ip13-display"]),
        ("brand=samsung", ["s22-display"]),
        ("brand=apple&device=iphone-14", ["ip13-14-deckel"]),
        ("brand=apple&device=iphone-13&type=display", ["ip13-display"]),
        ("type=back_cover", ["ip13-14-deckel"]),
        ("brand=nokia", []),
        ("brand=samsung&device=iphone-13", []),
    ],
)
def test_list_filters(client, catalog, query, expected):
    assert slugs(client.get(f"/api/v1/parts/?{query}")) == expected


@pytest.mark.django_db
def test_list_item_shape_has_no_merchant_data(client, catalog):
    item = next(
        i for i in client.get("/api/v1/parts/").json()["results"] if i["slug"] == "ip13-display"
    )
    assert item["sale_price_gross_cents"] == 8990
    assert item["part_type"] == "display"
    assert item["offer"] == {"condition": "aftermarket", "quality_grade": 4}
    assert "merchant" not in str(item)
    assert "purchase" not in str(item)


@pytest.mark.django_db
def test_list_is_paginated_by_24(client, merchants):
    for i in range(30):
        make_part(f"teil-{i:02d}", 1000, merchants[0])
    body = client.get("/api/v1/parts/").json()
    assert body["count"] == 30
    assert len(body["results"]) == 24
    assert len(client.get("/api/v1/parts/?page=2").json()["results"]) == 6


@pytest.mark.django_db
def test_sellable_parts_matches_offer_selection(catalog, merchants):
    # The list query and the checkout selection must agree on what can be sold.
    PurchaseTerms.objects.filter(merchant=merchants[0]).delete()
    PurchaseTerms.objects.create(
        merchant=merchants[0], part=catalog["s22"], kind="fixed", value=100, valid_from="2020-01-01"
    )
    for part in Part.objects.all():
        in_list = sellable_parts().filter(pk=part.pk).exists()
        assert in_list == (select_offer(part, 1) is not None), part.slug


@pytest.mark.django_db
def test_brands_endpoint_lists_brands_and_models_with_sellable_parts(client, catalog):
    body = client.get("/api/v1/brands/").json()
    assert [b["slug"] for b in body] == ["apple", "samsung"]
    apple = body[0]
    assert apple["name"] == "Apple"
    assert [(m["slug"], m["part_count"]) for m in apple["models"]] == [
        ("iphone-13", 2),
        ("iphone-14", 1),
    ]


@pytest.mark.django_db
def test_device_endpoint(client, catalog):
    body = client.get("/api/v1/devices/apple/iphone-13/").json()
    assert body == {
        "brand": {"slug": "apple", "name": "Apple"},
        "slug": "iphone-13",
        "name": "iPhone 13",
    }
    assert client.get("/api/v1/devices/samsung/iphone-13/").status_code == 404
    assert client.get("/api/v1/devices/apple/gibt-es-nicht/").status_code == 404


@pytest.mark.django_db
def test_part_detail_lists_fitting_devices(client, catalog):
    body = client.get("/api/v1/parts/ip13-14-deckel/").json()
    assert body["devices"] == [
        {"slug": "iphone-13", "name": "iPhone 13", "brand": {"slug": "apple", "name": "Apple"}},
        {"slug": "iphone-14", "name": "iPhone 14", "brand": {"slug": "apple", "name": "Apple"}},
    ]


@pytest.mark.django_db
def test_slug_change_keeps_the_old_slug_as_alias(client, catalog):
    part = catalog["d13"]
    part.slug = "iphone-13-display-incell"
    part.save()
    assert PartSlugAlias.objects.filter(slug="ip13-display", part=part).exists()
    body = client.get("/api/v1/parts/ip13-display/").json()
    assert body["slug"] == "iphone-13-display-incell"


@pytest.mark.django_db
def test_returning_to_an_old_slug_drops_the_alias(catalog):
    part = catalog["d13"]
    part.slug = "neu"
    part.save()
    part.slug = "ip13-display"
    part.save()
    assert list(PartSlugAlias.objects.filter(part=part).values_list("slug", flat=True)) == ["neu"]


@pytest.mark.django_db
def test_slug_taken_by_another_parts_alias_is_rejected(catalog):
    first = catalog["d13"]
    first.slug = "neuer-name"
    first.save()  # "ip13-display" is now an alias of `first`
    other = catalog["s22"]
    other.slug = "ip13-display"
    with pytest.raises(ValidationError):
        other.full_clean()


@pytest.mark.django_db
def test_device_slug_is_unique_per_brand(devices):
    apple = devices["ip13"].brand
    with pytest.raises(ValidationError):
        DeviceModel(brand=apple, name="Doppelt", slug="iphone-13").full_clean()
    DeviceModel(brand=devices["s22"].brand, name="iPhone 13?", slug="iphone-13").full_clean()


@pytest.mark.django_db
def test_offer_count_unaffected_by_multiple_devices(client, catalog):
    # A part fitting two models must appear once in an unfiltered list.
    assert slugs(client.get("/api/v1/parts/?brand=apple")).count("ip13-14-deckel") == 1
    assert Offer.objects.filter(part=catalog["deckel"]).count() == 1


@pytest.mark.django_db
def test_list_reports_available_part_types_ignoring_the_type_filter(client, catalog):
    body = client.get("/api/v1/parts/?brand=apple&device=iphone-13&type=display").json()
    assert body["part_types"] == ["back_cover", "display"]
    assert client.get("/api/v1/parts/?brand=samsung").json()["part_types"] == ["display"]


@pytest.mark.django_db
def test_saving_a_slug_that_redirects_elsewhere_is_refused(catalog, merchants):
    first = catalog["d13"]
    first.slug = "neuer-name"
    first.save()
    with pytest.raises(ValidationError):
        make_part("ip13-display", 1000, merchants[0])  # save() without full_clean()
    assert PartSlugAlias.objects.get(slug="ip13-display").part == first
