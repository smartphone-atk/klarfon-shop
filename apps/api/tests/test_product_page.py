import pytest

from catalog.models import Brand, DeviceModel, Offer, PartSpec
from tests.conftest import make_part


def grade(part, value):
    Offer.objects.filter(part=part).update(quality_grade=value)


@pytest.fixture
def displays(merchants):
    """Four iPhone 13 Pro displays in different qualities, and parts around them."""
    apple = Brand.objects.create(name="Apple", slug="apple")
    ip13p = DeviceModel.objects.create(brand=apple, name="iPhone 13 Pro", slug="iphone-13-pro")
    ip13 = DeviceModel.objects.create(brand=apple, name="iPhone 13", slug="iphone-13")
    parts = {}
    for slug, price, value, name in [
        ("pulled", 21900, 5, "ORG-Pulled"),
        ("oem", 12900, 4, "OEM Soft-OLED"),
        ("soft", 9900, 3, "Soft-OLED"),
        ("incell", 6900, 2, ""),
    ]:
        part = make_part(slug, price, merchants[0])
        part.variant_name_de = name
        part.save()
        part.devices.set([ip13p])
        grade(part, value)
        parts[slug] = part
    # Not variants: other type, other device set, cannot be bought, switched off.
    port = make_part("port", 2900, merchants[0])
    port.part_type = "charging_port"
    port.save()
    port.devices.set([ip13p])
    both = make_part("both", 8900, merchants[0])
    both.devices.set([ip13p, ip13])
    gone = make_part("gone", 7900, merchants[0], stock=0)
    gone.devices.set([ip13p])
    off = make_part("off", 7900, merchants[0])
    off.active = False
    off.save()
    off.devices.set([ip13p])
    return parts


def detail(client, slug):
    response = client.get(f"/api/v1/parts/{slug}/")
    assert response.status_code == 200
    return response.json()


@pytest.mark.django_db
def test_variants_are_sellable_parts_of_the_same_type_for_the_same_devices(client, displays):
    body = detail(client, "oem")
    assert [v["slug"] for v in body["variants"]] == ["pulled", "oem", "soft", "incell"]
    assert [v["current"] for v in body["variants"]] == [False, True, False, False]


@pytest.mark.django_db
def test_each_variant_carries_what_its_tile_shows(client, displays):
    PartSpec.objects.create(part=displays["pulled"], label_de="Panel", value_de="OLED", position=1)
    pulled = detail(client, "oem")["variants"][0]
    assert pulled == {
        "slug": "pulled",
        "variant_name": "ORG-Pulled",
        "sale_price_gross_cents": 21900,
        "condition": "aftermarket",
        "quality_grade": 5,
        "specs": [{"label": "Panel", "value": "OLED"}],
        "current": False,
    }
    # Without a short name the storefront shows the condition instead.
    assert detail(client, "oem")["variants"][3]["variant_name"] == ""


@pytest.mark.django_db
def test_equal_grades_list_the_dearer_part_first(client, displays):
    grade(displays["soft"], 4)
    assert [v["slug"] for v in detail(client, "soft")["variants"]] == [
        "pulled",
        "oem",
        "soft",
        "incell",
    ]


@pytest.mark.django_db
def test_a_part_without_siblings_lists_only_itself(client, displays):
    assert [v["slug"] for v in detail(client, "port")["variants"]] == ["port"]
    assert [v["slug"] for v in detail(client, "both")["variants"]] == ["both"]


@pytest.mark.django_db
def test_a_part_that_cannot_be_bought_lists_no_variants(client, displays):
    assert detail(client, "gone")["variants"] == []


@pytest.mark.django_db
def test_specs_are_listed_in_their_order(client, displays):
    oem = displays["oem"]
    PartSpec.objects.create(part=oem, label_de="Auflösung", value_de="2532 × 1170", position=2)
    PartSpec.objects.create(part=oem, label_de="Panel", value_de="Soft-OLED", position=1)
    assert detail(client, "oem")["specs"] == [
        {"label": "Panel", "value": "Soft-OLED"},
        {"label": "Auflösung", "value": "2532 × 1170"},
    ]


@pytest.mark.django_db
def test_related_parts_share_a_device_and_are_not_variants(client, displays):
    related = [p["slug"] for p in detail(client, "oem")["related"]]
    assert sorted(related) == ["both", "port"]
    assert "price" not in detail(client, "oem")["related"][0]  # list format


@pytest.mark.django_db
def test_related_parts_are_at_most_four(client, displays, merchants):
    device = displays["oem"].devices.get()
    for n in range(6):
        extra = make_part(f"extra-{n}", 1000 + n, merchants[0])
        extra.part_type = "camera"
        extra.save()
        extra.devices.set([device])
    assert len(detail(client, "oem")["related"]) == 4
