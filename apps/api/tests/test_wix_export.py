"""Catalogue export in Wix Stores' CSV import format, new product catalog (ADR 0029)."""

import csv
import io
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image

from catalog.models import Brand, DeviceModel, Offer, PartImage, PartSpec
from catalog.wix_export import COLUMNS, wix_csv
from tests.conftest import make_part


def png():
    buf = io.BytesIO()
    Image.new("RGB", (600, 600)).save(buf, format="PNG")
    return SimpleUploadedFile("x.png", buf.getvalue(), content_type="image/png")


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


@pytest.fixture
def shop(settings, tmp_path, merchants):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.PUBLIC_API_URL = "https://api.klarfon.example"
    a, b = merchants
    apple = Brand.objects.create(name="Apple", slug="apple")
    iphone = DeviceModel.objects.create(brand=apple, name="iPhone 13", slug="iphone-13")
    part = make_part("display-iphone-13", 11990, a, stock=3)
    part.title_de = "Display passend für iPhone 13"
    part.description_de = "Soft-OLED mit Rahmen."
    part.ean = "4006381333931"
    part.manufacturer_name = "Demo Hersteller GmbH"
    part.manufacturer_address = "Musterstraße 1, 10115 Berlin"
    part.save()
    part.devices.add(iphone)
    # A second merchant with the same part adds to the stock.
    Offer.objects.create(
        part=part,
        merchant=b,
        merchant_sku="B-1",
        stock_qty=2,
        condition="aftermarket",
        quality_grade=4,
    )
    PartSpec.objects.create(part=part, label_de="Panel", value_de="Soft-OLED", position=1)
    PartImage.objects.create(part=part, image=png(), alt_de="Vorderseite", position=1)
    PartImage.objects.create(part=part, image=png(), alt_de="Rückseite", position=2)
    return part


@pytest.mark.django_db
def test_header_is_wix_new_catalog_template(shop):
    header = next(csv.reader(io.StringIO(wix_csv())))
    assert header == COLUMNS
    assert header[:3] == ["handle", "fieldType", "name"]
    assert "productOptionChoices[1]" in header and "modifierDescription[1]" in header


@pytest.mark.django_db
def test_one_product_row_and_one_media_row_per_photo(shop):
    product, *media = rows(wix_csv())
    assert product["fieldType"] == "PRODUCT"
    assert product["handle"] == "display-iphone-13"
    assert product["name"] == "Display passend für iPhone 13"
    assert product["visible"] == "TRUE"
    assert product["price"] == "119.90"
    assert product["inventory"] == "5"  # 3 from A + 2 from B
    assert product["sku"] == f"KF-{shop.pk}"
    assert product["barcode"] == "4006381333931"
    assert product["brand"] == "Apple"  # the device brand; the manufacturer is in the text
    assert product["categorySlugs"] == "Apple iPhone 13;Display"
    assert product["primaryCategorySlug"] == "Apple iPhone 13"
    assert product["ribbon"] == ""  # no badges (CLAUDE.md)
    assert [m["fieldType"] for m in media] == ["MEDIA", "MEDIA"]
    assert all(m["handle"] == "display-iphone-13" for m in media)
    assert media[0]["media"].startswith("https://api.klarfon.example/media/parts/")
    assert [m["mediaAltText"] for m in media] == ["Vorderseite", "Rückseite"]
    assert media[0]["name"] == "" and media[0]["price"] == ""


@pytest.mark.django_db
def test_cost_is_the_purchase_price_of_the_offer_that_would_sell(shop):
    product = rows(wix_csv())[0]
    # Default terms in the fixtures: 60 % of the net price. 119,90 gross at 19 % = 100,76 net.
    assert product["cost"] == "60.46"


@pytest.mark.django_db
def test_description_carries_what_the_product_page_shows(shop):
    text = rows(wix_csv())[0]["plainDescription"]
    assert text.startswith("Soft-OLED mit Rahmen.")
    assert "Passend für: Apple iPhone 13" in text
    assert "Panel: Soft-OLED" in text
    assert "Zustand: Nachbau" in text
    assert "Gewährleistung: 24 Monate" in text
    assert "Klarfon-Qualitätsbewertung (eigene Einschätzung): 4 von 5" in text
    assert "Hersteller: Demo Hersteller GmbH, Musterstraße 1, 10115 Berlin" in text
    for word in ("geprüft", "zertifiziert", "unabhängig", "Testsieger"):
        assert word not in text.lower()


@pytest.mark.django_db
def test_nothing_to_sell_is_out_of_stock_and_inactive_parts_are_left_out(shop, merchants):
    Offer.objects.update(stock_qty=0)
    other = make_part("cover-x", 2380, merchants[0])
    other.active = False
    other.save()
    products = [r for r in rows(wix_csv()) if r["fieldType"] == "PRODUCT"]
    assert [p["handle"] for p in products] == ["display-iphone-13"]
    assert products[0]["inventory"] == "OUT_OF_STOCK"
    assert products[0]["cost"] == ""  # no offer would sell it


@pytest.mark.django_db
def test_limits_of_the_format_are_respected(shop):
    shop.title_de = "D" * 120
    shop.ean = "123"  # not a valid GTIN
    shop.save()
    product = rows(wix_csv())[0]
    assert len(product["name"]) == 80 and product["name"].endswith("…")
    assert product["barcode"] == ""


@pytest.mark.django_db
def test_admin_download_and_command(admin_client, shop, tmp_path):
    res = admin_client.get("/admin/catalog/part/wix-export/")
    assert res.status_code == 200
    assert res["Content-Type"].startswith("text/csv")
    assert "klarfon-wix-produkte.csv" in res["Content-Disposition"]
    assert res.content.decode("utf-8").splitlines()[0].startswith("handle,fieldType,name")
    out = tmp_path / "wix.csv"
    call_command("export_wix_csv", str(out))
    assert out.read_text(encoding="utf-8").startswith("handle,fieldType,name")
    call_command("export_wix_csv", str(out), "--no-media")
    assert [r["fieldType"] for r in rows(out.read_text(encoding="utf-8"))] == ["PRODUCT"]


@pytest.mark.django_db
def test_export_needs_the_admin(client, shop):
    assert client.get("/admin/catalog/part/wix-export/").status_code == 302


# The storefront reads these lines back (apps/storefront/server/wix/description.ts).
# Both sides test against this one file, so a label changed on one side fails a test.
CONTRACT = Path(__file__).resolve().parents[2] / "storefront/tests/fixtures/wix-description.txt"


@pytest.mark.django_db
def test_description_matches_the_storefront_contract(shop):
    shop.eu_contact = "Demo EU GmbH, Berlin"
    shop.safety_info_de = "Einbau nur durch Fachleute."
    shop.save()
    text = rows(wix_csv())[0]["plainDescription"]
    assert text == CONTRACT.read_text(encoding="utf-8").rstrip("\n")
