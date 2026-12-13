import pytest
from django.contrib.auth import get_user_model
from django.db import transaction

from audit.models import AuditLog
from audit.services import record, snapshot
from catalog.models import Offer, Part
from orders.models import Fulfilment, Order
from orders.services import InvalidTransition, transition_fulfilment, transition_order
from pricing.models import PurchaseTerms
from tests.conftest import make_part


@pytest.fixture
def admin_client_user(client, db):
    user = get_user_model().objects.create_superuser("chef", "chef@example.com", "x-test-only")
    client.force_login(user)
    return client, user


@pytest.mark.django_db
def test_order_transition_is_audited():
    order = Order.objects.create(email="k@example.com")
    transition_order(order, "paid", actor_label="stripe")
    entry = AuditLog.objects.get()
    assert entry.action == "order.status"
    assert entry.object_id == str(order.pk)
    assert entry.before == {"status": "pending_payment"}
    assert entry.after == {"status": "paid"}
    assert entry.actor_label == "stripe"


@pytest.mark.django_db
def test_rejected_transition_writes_no_audit():
    order = Order.objects.create(email="k@example.com", status="completed")
    with pytest.raises(InvalidTransition):
        transition_order(order, "paid")
    assert AuditLog.objects.count() == 0


@pytest.mark.django_db
def test_audit_rolls_back_with_the_change():
    order = Order.objects.create(email="k@example.com")
    with pytest.raises(RuntimeError), transaction.atomic():
        transition_order(order, "paid")
        raise RuntimeError("boom")
    assert AuditLog.objects.count() == 0
    order.refresh_from_db()
    assert order.status == "pending_payment"


@pytest.mark.django_db
def test_fulfilment_transition_and_auto_complete_are_audited(merchants):
    order = Order.objects.create(email="k@example.com", status="paid")
    f = Fulfilment.objects.create(order=order, merchant=merchants[0], status="confirmed")
    transition_fulfilment(f, "shipped")
    actions = list(AuditLog.objects.order_by("id").values_list("action", flat=True))
    assert actions == ["fulfilment.status", "order.status"]


@pytest.mark.django_db
def test_admin_change_of_purchase_terms_is_audited(admin_client_user, merchants):
    client, user = admin_client_user
    t = PurchaseTerms.objects.get(merchant=merchants[0])
    res = client.post(
        f"/admin/pricing/purchaseterms/{t.pk}/change/",
        {
            "merchant": t.merchant_id,
            "part": "",
            "kind": "percent",
            "value": 5500,
            "valid_from": "2020-01-01",
            "valid_to": "",
            "note": "neu verhandelt",
        },
    )
    assert res.status_code == 302, res.content[:500]
    entry = AuditLog.objects.get(action="purchaseterms.change")
    assert entry.actor == user
    assert entry.before["value"] == 6000
    assert entry.after["value"] == 5500


@pytest.mark.django_db
def test_admin_cannot_delete_purchase_terms(admin_client_user, merchants):
    client, _ = admin_client_user
    t = PurchaseTerms.objects.get(merchant=merchants[0])
    res = client.post(f"/admin/pricing/purchaseterms/{t.pk}/delete/", {"post": "yes"})
    assert res.status_code == 403
    assert PurchaseTerms.objects.filter(pk=t.pk).exists()


@pytest.mark.django_db
def test_admin_change_of_offer_grade_is_audited(admin_client_user, merchants):
    client, user = admin_client_user
    part = make_part("audit-teil", 1000, merchants[0])
    offer = part.offers.get()
    data = {
        "slug": part.slug,
        "part_type": "display",
        "ean": "",
        "title_de": part.title_de,
        "description_de": "",
        "manufacturer_name": "",
        "manufacturer_address": "",
        "eu_contact": "",
        "safety_info_de": "",
        "sale_price_gross_cents": 1000,
        "vat_rate_bp": 1900,
        "active": "on",
        "images-TOTAL_FORMS": 0,
        "images-INITIAL_FORMS": 0,
        "images-MIN_NUM_FORMS": 0,
        "images-MAX_NUM_FORMS": 1000,
        "specs-TOTAL_FORMS": 0,
        "specs-INITIAL_FORMS": 0,
        "specs-MIN_NUM_FORMS": 0,
        "specs-MAX_NUM_FORMS": 1000,
        "slug_aliases-TOTAL_FORMS": 0,
        "slug_aliases-INITIAL_FORMS": 0,
        "slug_aliases-MIN_NUM_FORMS": 0,
        "slug_aliases-MAX_NUM_FORMS": 1000,
        "offers-TOTAL_FORMS": 1,
        "offers-INITIAL_FORMS": 1,
        "offers-MIN_NUM_FORMS": 0,
        "offers-MAX_NUM_FORMS": 1000,
        "offers-0-id": offer.pk,
        "offers-0-part": part.pk,
        "offers-0-merchant": offer.merchant_id,
        "offers-0-merchant_sku": offer.merchant_sku,
        "offers-0-stock_qty": 5,
        "offers-0-condition": "aftermarket",
        "offers-0-quality_grade": 2,
        "offers-0-warranty_months": 24,
        "offers-0-priority": 0,
        "offers-0-active": "on",
    }
    res = client.post(f"/admin/catalog/part/{part.pk}/change/", data)
    assert res.status_code == 302, res.content[:800]
    entry = AuditLog.objects.get(action="offer.change")
    assert entry.before["quality_grade"] == 4
    assert entry.after["quality_grade"] == 2
    assert Offer.objects.get(pk=offer.pk).quality_grade == 2


@pytest.mark.django_db
def test_audit_log_is_read_only_in_admin(admin_client_user):
    client, _ = admin_client_user
    assert client.get("/admin/audit/auditlog/add/").status_code == 403


@pytest.mark.django_db
def test_admin_rejects_overlapping_terms_with_a_form_error(admin_client_user, merchants):
    client, _ = admin_client_user
    res = client.post(
        "/admin/pricing/purchaseterms/add/",
        {
            "merchant": merchants[0].pk,
            "part": "",
            "kind": "percent",
            "value": 5000,
            "valid_from": "2026-01-01",
            "valid_to": "",
            "note": "",
        },
    )
    assert res.status_code == 200
    assert "Overlapping default terms" in res.content.decode()
    assert PurchaseTerms.objects.filter(merchant=merchants[0]).count() == 1
    assert not AuditLog.objects.filter(action="purchaseterms.add").exists()


@pytest.mark.django_db
def test_snapshot_of_a_part_with_devices_stores_their_ids(merchants):
    from catalog.models import Brand, DeviceModel

    part = make_part("mit-geraeten", 1000, merchants[0])
    brand = Brand.objects.create(name="Apple", slug="apple")
    device = DeviceModel.objects.create(brand=brand, name="iPhone 13", slug="iphone-13")
    part.devices.set([device])
    data = snapshot(Part.objects.get(pk=part.pk))
    assert data["devices"] == [device.pk]
    record("part.change", part, before=data, after=data)  # must be storable as JSON
