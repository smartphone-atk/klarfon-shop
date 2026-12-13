import io
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image

from catalog.models import PartImage
from merchantfeed.models import MerchantSyncState
from merchantfeed.payload import build_product_input, product_input_name
from merchantfeed.sync import sync
from pricing.models import PurchaseTerms
from tests.conftest import make_part


def png():
    buf = io.BytesIO()
    Image.new("RGB", (600, 600)).save(buf, format="PNG")
    return SimpleUploadedFile("x.png", buf.getvalue(), content_type="image/png")


@pytest.fixture
def feed_settings(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.PUBLIC_API_URL = "https://api.klarfon.example"
    settings.STOREFRONT_URL = "https://klarfon.example"
    settings.MERCHANT_ACCOUNT_ID = "123456"
    settings.MERCHANT_DATA_SOURCE_ID = "777"
    return settings


@pytest.fixture
def part(merchants, feed_settings):
    p = make_part("display-feed", 8990, merchants[0])
    p.ean = "4006381333931"
    p.manufacturer_name = "Demo Hersteller GmbH"
    p.description_de = "Ein Display."
    p.save()
    PartImage.objects.create(part=p, image=png(), alt_de="Vorderseite", position=1)
    return p


@pytest.mark.django_db
def test_payload_follows_merchant_api_v1(part):
    payload = build_product_input(part)
    assert payload["offerId"] == "display-feed"
    assert payload["contentLanguage"] == "de"
    assert payload["feedLabel"] == "DE"
    attrs = payload["productAttributes"]
    assert attrs["title"] == "Teil display-feed"
    assert attrs["link"] == "https://klarfon.example/teile/display-feed"
    assert attrs["imageLink"].startswith("https://api.klarfon.example/media/parts/")
    assert attrs["price"] == {"amountMicros": "89900000", "currencyCode": "EUR"}
    assert attrs["availability"] == "IN_STOCK"
    assert attrs["condition"] == "NEW"  # aftermarket parts are new
    assert attrs["gtins"] == ["4006381333931"]
    assert attrs["shipping"] == [
        {"country": "DE", "price": {"amountMicros": "0", "currencyCode": "EUR"}}
    ]
    assert "brand" not in attrs  # never the device brand; maker unknown as a brand
    assert "identifierExists" not in attrs


@pytest.mark.django_db
def test_without_gtin_the_item_says_it_has_no_identifier(part):
    part.ean = ""
    part.save()
    attrs = build_product_input(part)["productAttributes"]
    assert "gtins" not in attrs
    assert attrs["identifierExists"] is False


@pytest.mark.django_db
def test_refurbished_condition(part):
    part.offers.update(condition="refurbished")
    assert build_product_input(part)["productAttributes"]["condition"] == "REFURBISHED"


def test_product_input_name_is_base64url_encoded(settings):
    settings.MERCHANT_ACCOUNT_ID = "123"
    assert product_input_name("sku/123") == "accounts/123/productInputs/ZGV-REV-c2t1LzEyMw"


def fake_session():
    session = mock.Mock()
    session.post.return_value = mock.Mock(status_code=200, json=lambda: {})
    session.delete.return_value = mock.Mock(status_code=200)
    return session


@pytest.mark.django_db
def test_sync_inserts_changed_products_once(part):
    session = fake_session()
    report = sync(session=session)
    assert report["inserted"] == 1
    (call,) = session.post.call_args_list
    assert call.args[0] == (
        "https://merchantapi.googleapis.com/products/v1/accounts/123456/productInputs:insert"
    )
    assert call.kwargs["params"] == {"dataSource": "accounts/123456/dataSources/777"}
    assert call.kwargs["json"]["offerId"] == "display-feed"
    assert sync(session=session)["unchanged"] == 1
    assert session.post.call_count == 1


@pytest.mark.django_db
def test_sync_resends_after_a_price_change(part):
    session = fake_session()
    sync(session=session)
    part.sale_price_gross_cents = 7990
    part.save()
    assert sync(session=session)["inserted"] == 1
    assert (
        session.post.call_args.kwargs["json"]["productAttributes"]["price"]["amountMicros"]
        == "79900000"
    )


@pytest.mark.django_db
def test_sync_deletes_products_that_stopped_being_sellable(part, merchants):
    session = fake_session()
    sync(session=session)
    PurchaseTerms.objects.filter(merchant=merchants[0]).delete()
    report = sync(session=session)
    assert report["deleted"] == 1
    url = session.delete.call_args.args[0]
    assert url.startswith(
        "https://merchantapi.googleapis.com/products/v1/accounts/123456/productInputs/"
    )
    assert not MerchantSyncState.objects.exists()


@pytest.mark.django_db
def test_parts_without_image_are_skipped_and_reported(part):
    part.images.all().delete()
    session = fake_session()
    report = sync(session=session)
    assert report["skipped_no_image"] == ["display-feed"]
    session.post.assert_not_called()


@pytest.mark.django_db
def test_api_errors_are_recorded_not_raised(part):
    session = fake_session()
    session.post.return_value = mock.Mock(status_code=400, text='{"error": "bad"}')
    report = sync(session=session)
    assert report["errors"] == ["display-feed"]
    assert not MerchantSyncState.objects.exists()  # retried next run


@pytest.mark.django_db
def test_dry_run_makes_no_calls(part):
    session = fake_session()
    report = sync(session=session, dry_run=True)
    assert report["inserted"] == 1
    session.post.assert_not_called()
    assert not MerchantSyncState.objects.exists()


@pytest.mark.django_db
def test_command_without_configuration_explains_what_is_missing(settings, capsys):
    settings.MERCHANT_ACCOUNT_ID = ""
    call_command("sync_merchant_center")
    assert "MERCHANT_ACCOUNT_ID" in capsys.readouterr().out
