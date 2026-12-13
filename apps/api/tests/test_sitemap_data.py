import datetime as dt

import pytest
from django.utils import timezone

from catalog.models import Brand, DeviceModel
from content.models import LegalPage, LegalPageVersion
from pricing.models import PurchaseTerms
from tests.conftest import make_part


@pytest.mark.django_db
def test_sitemap_lists_only_indexable_pages(client, merchants):
    apple = Brand.objects.create(name="Apple", slug="apple")
    ip13 = DeviceModel.objects.create(brand=apple, name="iPhone 13", slug="iphone-13")
    DeviceModel.objects.create(brand=apple, name="iPhone 99", slug="iphone-99")  # no parts
    sellable = make_part("verkaeuflich", 1000, merchants[0])
    sellable.devices.set([ip13])
    hidden = make_part("ohne-konditionen", 1000, merchants[1])
    hidden.devices.set([ip13])
    PurchaseTerms.objects.filter(merchant=merchants[1]).delete()
    page = LegalPage.objects.create(slug="impressum")
    LegalPageVersion.objects.create(
        page=page, title="Impressum", body="x", effective_from=timezone.now() - dt.timedelta(days=1)
    )
    body = client.get("/api/v1/sitemap/").json()
    assert [p["slug"] for p in body["parts"]] == ["verkaeuflich"]
    assert body["parts"][0]["updated_at"]
    assert body["brands"] == ["apple"]
    assert body["devices"] == [{"brand": "apple", "slug": "iphone-13"}]
    assert body["legal"] == ["impressum"]
