import pytest
from django.core.cache import cache

from catalog.models import Brand, DeviceModel, Offer
from content.models import LegalPage
from tests.conftest import make_part


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()  # search is rate-limited


@pytest.fixture
def shelf(merchants):
    apple = Brand.objects.create(name="Apple", slug="apple")
    ip13 = DeviceModel.objects.create(brand=apple, name="iPhone 13 Pro", slug="iphone-13-pro")
    ip12 = DeviceModel.objects.create(brand=apple, name="iPhone 12", slug="iphone-12")
    display = make_part("ip13p-display-oem", 12900, merchants[0])
    display.title_de = "Display OEM Soft-OLED"
    display.save()
    display.devices.set([ip13])
    akku = make_part("ip12-akkudeckel", 2900, merchants[0])
    akku.title_de = "Akkudeckel schwarz"
    akku.part_type = "back_cover"
    akku.save()
    akku.devices.set([ip12])
    gone = make_part("ip13p-kamera", 4900, merchants[0], stock=0)
    gone.title_de = "Kamera hinten"
    gone.save()
    gone.devices.set([ip13])
    return ip13, display


def search(client, q):
    return client.get("/api/v1/search/", {"q": q})


@pytest.mark.django_db
def test_search_finds_parts_by_title_and_by_device(client, shelf):
    body = search(client, "display").json()
    assert [p["slug"] for p in body["parts"]] == ["ip13p-display-oem"]
    body = search(client, "13 pro").json()
    assert [d["slug"] for d in body["devices"]] == ["iphone-13-pro"]
    assert [p["slug"] for p in body["parts"]] == ["ip13p-display-oem"]


@pytest.mark.django_db
def test_search_never_lists_parts_that_cannot_be_bought(client, shelf):
    assert search(client, "kamera").json()["parts"] == []
    Offer.objects.filter(part__slug="ip13p-display-oem").update(stock_qty=0)
    assert search(client, "display").json()["parts"] == []


@pytest.mark.django_db
def test_search_needs_two_characters_and_is_case_insensitive(client, shelf):
    assert search(client, "d").json() == {"query": "d", "devices": [], "parts": []}
    assert search(client, "IPHONE 12").json()["devices"][0]["name"] == "iPhone 12"


@pytest.mark.django_db
def test_search_is_rate_limited(client, shelf, settings):
    settings.SEARCH_RATE = (2, 60)
    assert search(client, "display").status_code == 200
    assert search(client, "display").status_code == 200
    assert search(client, "display").status_code == 429


@pytest.mark.django_db
def test_repair_and_about_pages_are_editable_content_pages(client):
    from django.core.management import call_command

    call_command("seed_demo")
    for slug, title in [("reparatur", "Reparatur"), ("ueber-uns", "Über uns")]:
        assert LegalPage.objects.filter(slug=slug).exists()
        body = client.get(f"/api/v1/legal/{slug}/").json()
        assert body["title"] == title and "[Platzhalter]" in body["html"]
