"""Returns after a withdrawal (ADR 0027): where parts go back, receipt, refund."""

import datetime as dt
import re

import pytest
from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from audit.models import AuditLog
from catalog.models import Merchant
from invoicing.models import Invoice
from orders.models import Fulfilment
from payments.models import Refund
from tests.test_refunds import line, order, seller, settle, stripe_ok  # noqa: F401  (fixtures)
from withdrawals.models import Return, ReturnPolicy, WithdrawalRequest
from withdrawals.returns import (
    ReturnError,
    create_returns,
    destination_for,
    mark_received,
    note_proof,
    refund_return,
    returnable,
)

FS = Fulfilment.Status
LINK = re.compile(r"https?://[^\s\"<>]+/haendler/ruecksendung/([A-Za-z0-9_-]{40,})/")
KLARFON = "Klarfon Retouren\nRetourenstr. 1\n10115 Berlin"
SHOP_A = "Händler A\nLagerweg 2\n12043 Berlin"


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()


@pytest.fixture
def policy(db):
    p = ReturnPolicy.current()
    p.default_destination = ReturnPolicy.Destination.KLARFON
    p.klarfon_address = KLARFON
    p.save()
    return p


@pytest.fixture
def shipped(order, policy, settings):  # noqa: F811
    """Display (2×, merchant A) and cover (1×, merchant B), both shipped."""
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.SHIPPED)
    a = line(order, "display-a").fulfilment.merchant
    Merchant.objects.filter(pk=a.pk).update(return_address=SHOP_A)
    return order


@pytest.fixture
def withdrawal(shipped):
    return WithdrawalRequest.objects.create(
        name="Erika Mustermann",
        email="kunde@example.com",
        order_number=shipped.number,
        order=shipped,
    )


def merchant_of(o, slug):
    m = line(o, slug).fulfilment.merchant
    m.refresh_from_db()
    return m


# --- where the parts go ------------------------------------------------------------------


@pytest.mark.django_db
def test_destination_follows_the_default_unless_the_merchant_overrides_it(shipped, policy):
    a = merchant_of(shipped, "display-a")
    assert destination_for(a) == (ReturnPolicy.Destination.KLARFON, KLARFON)
    a.return_to = Merchant.ReturnTo.MERCHANT
    assert destination_for(a) == (ReturnPolicy.Destination.MERCHANT, SHOP_A)
    policy.default_destination = ReturnPolicy.Destination.MERCHANT
    policy.save()
    a.return_to = Merchant.ReturnTo.DEFAULT
    assert destination_for(a)[0] == ReturnPolicy.Destination.MERCHANT
    a.return_to = Merchant.ReturnTo.KLARFON
    assert destination_for(a)[0] == ReturnPolicy.Destination.KLARFON


@pytest.mark.django_db
def test_a_missing_return_address_is_refused(shipped, policy):
    b = merchant_of(shipped, "akku-deckel-b")
    b.return_to = Merchant.ReturnTo.MERCHANT  # B has no return address
    with pytest.raises(ReturnError, match="Rücksendeadresse"):
        destination_for(b)
    policy.klarfon_address = ""
    policy.save()
    with pytest.raises(ReturnError, match="Rücksendeadresse"):
        destination_for(merchant_of(shipped, "display-a"))


# --- creating returns --------------------------------------------------------------------


@pytest.mark.django_db
def test_only_shipped_quantities_can_go_back(order, policy):  # noqa: F811
    settle(order, "display-a", FS.SHIPPED)
    settle(order, "akku-deckel-b", FS.REJECTED)
    assert returnable(order) == {line(order, "display-a").pk: 2, line(order, "akku-deckel-b").pk: 0}


@pytest.mark.django_db
def test_one_return_per_merchant_with_destination_frozen(
    withdrawal, django_capture_on_commit_callbacks, admin_user
):
    o = withdrawal.order
    a = merchant_of(o, "display-a")
    Merchant.objects.filter(pk=a.pk).update(return_to=Merchant.ReturnTo.MERCHANT)
    with django_capture_on_commit_callbacks(execute=True):
        returns = create_returns(
            withdrawal,
            [(line(o, "display-a"), 1), (line(o, "akku-deckel-b"), 1)],
            actor=admin_user,
        )
    by_merchant = {r.fulfilment.merchant.name: r for r in returns}
    assert by_merchant["Haendler A"].destination == "merchant"
    assert by_merchant["Haendler A"].address == SHOP_A
    assert by_merchant["Haendler B"].destination == "klarfon"
    assert by_merchant["Haendler B"].address == KLARFON
    assert all(r.status == Return.Status.EXPECTED for r in returns)
    # Changing the settings later does not move a return that was announced.
    Merchant.objects.filter(pk=a.pk).update(return_address="Neu")
    assert Return.objects.get(pk=by_merchant["Haendler A"].pk).address == SHOP_A
    assert returnable(o)[line(o, "display-a").pk] == 1
    assert AuditLog.objects.filter(action="return.create").count() == 2


@pytest.mark.django_db
def test_the_customer_gets_each_address_and_merchants_are_told(
    withdrawal, django_capture_on_commit_callbacks
):
    o = withdrawal.order
    a = merchant_of(o, "display-a")
    Merchant.objects.filter(pk=a.pk).update(return_to=Merchant.ReturnTo.MERCHANT)
    with django_capture_on_commit_callbacks(execute=True):
        create_returns(withdrawal, [(line(o, "display-a"), 2), (line(o, "akku-deckel-b"), 1)])
    customer = [m for m in mail.outbox if m.to == ["kunde@example.com"]]
    assert len(customer) == 1
    body = customer[0].body
    assert withdrawal.reference in customer[0].subject
    assert "Lagerweg 2" in body and "Retourenstr. 1" in body
    to_a = [m for m in mail.outbox if m.to == [a.contact_email]][0]
    to_b = [m for m in mail.outbox if m.to == [merchant_of(o, "akku-deckel-b").contact_email]][0]
    assert LINK.search(to_a.body)  # A receives the parts: link to confirm receipt
    assert not LINK.search(to_b.body)  # B's parts go to Klarfon: information only
    assert "Teil akku-deckel-b" in to_b.body and "Teil display-a" not in to_b.body


@pytest.mark.django_db
def test_more_than_was_shipped_or_a_withdrawal_without_order_is_refused(withdrawal):
    o = withdrawal.order
    with pytest.raises(ReturnError, match="höchstens"):
        create_returns(withdrawal, [(line(o, "display-a"), 3)])
    create_returns(withdrawal, [(line(o, "display-a"), 2)])
    with pytest.raises(ReturnError, match="höchstens"):
        create_returns(withdrawal, [(line(o, "display-a"), 1)])
    loose = WithdrawalRequest.objects.create(name="X", email="x@example.com")
    with pytest.raises(ReturnError, match="Bestellung"):
        create_returns(loose, [(line(o, "akku-deckel-b"), 1)])


# --- receipt and refund ------------------------------------------------------------------


@pytest.mark.django_db
def test_no_refund_before_the_goods_are_back_or_proof_is_noted(withdrawal, stripe_ok):  # noqa: F811
    o = withdrawal.order
    (ret,) = create_returns(withdrawal, [(line(o, "display-a"), 2)])
    with pytest.raises(ReturnError, match="erhalten|Nachweis"):
        refund_return(ret)
    note_proof(ret, "DHL 00340434161234567890")
    refund = refund_return(ret)
    assert refund.status == Refund.Status.SUCCEEDED
    assert refund.amount_cents == 2 * 11900


@pytest.mark.django_db
def test_received_return_refunds_exactly_its_lines_and_closes_the_withdrawal(
    withdrawal,
    stripe_ok,  # noqa: F811
    admin_user,
):
    o = withdrawal.order
    ret_a, ret_b = sorted(
        create_returns(withdrawal, [(line(o, "display-a"), 1), (line(o, "akku-deckel-b"), 1)]),
        key=lambda r: r.fulfilment.merchant.name,
    )
    mark_received(ret_a, actor=admin_user)
    ret_a.refresh_from_db()
    assert ret_a.status == Return.Status.RECEIVED and ret_a.received_at
    refund = refund_return(ret_a, actor=admin_user)
    assert [(rl.order_line.part.slug, rl.qty) for rl in refund.lines.all()] == [("display-a", 1)]
    assert withdrawal.reference in refund.reason
    assert o.invoices.filter(kind=Invoice.Kind.CANCELLATION).count() == 1
    ret_a.refresh_from_db()
    assert ret_a.status == Return.Status.REFUNDED and ret_a.refund == refund
    withdrawal.refresh_from_db()
    assert not withdrawal.handled  # B is still out
    with pytest.raises(ReturnError, match="schon"):
        refund_return(ret_a)
    mark_received(ret_b)
    refund_return(ret_b)
    withdrawal.refresh_from_db()
    assert withdrawal.handled


@pytest.mark.django_db
def test_the_withdrawal_deadline_is_14_days_from_receipt(withdrawal):
    from withdrawals.returns import refund_deadline

    assert refund_deadline(withdrawal) == timezone.localdate(withdrawal.received_at) + dt.timedelta(
        days=14
    )


# --- the merchant's link -----------------------------------------------------------------


def merchant_link(withdrawal, django_capture_on_commit_callbacks, slugs=("display-a",)):
    o = withdrawal.order
    Merchant.objects.update(return_to=Merchant.ReturnTo.MERCHANT, return_address=SHOP_A)
    with django_capture_on_commit_callbacks(execute=True):
        returns = create_returns(withdrawal, [(line(o, s), 1) for s in slugs])
    tokens = {}
    for m in mail.outbox:
        match = LINK.search(m.body)
        if match:
            tokens[m.to[0]] = match.group(1)
    return returns, tokens


@pytest.mark.django_db
def test_merchant_confirms_receipt_through_its_own_link(
    client, withdrawal, django_capture_on_commit_callbacks
):
    (ret,), tokens = merchant_link(withdrawal, django_capture_on_commit_callbacks)
    token = tokens[ret.fulfilment.merchant.contact_email]
    url = f"/haendler/ruecksendung/{token}/"
    page = client.get(url)
    assert page.status_code == 200
    assert "Teil display-a" in page.content.decode()
    assert page["X-Robots-Tag"] == "noindex, nofollow"
    assert client.post(url, {"action": "received"}).status_code == 200
    ret.refresh_from_db()
    assert ret.status == Return.Status.RECEIVED
    assert AuditLog.objects.filter(action="return.received", actor_label="merchant").exists()


@pytest.mark.django_db
def test_a_merchant_link_shows_only_its_own_return(
    client, withdrawal, django_capture_on_commit_callbacks
):
    returns, tokens = merchant_link(
        withdrawal, django_capture_on_commit_callbacks, slugs=("display-a", "akku-deckel-b")
    )
    a_mail = merchant_of(withdrawal.order, "display-a").contact_email
    body = client.get(f"/haendler/ruecksendung/{tokens[a_mail]}/").content.decode()
    assert "Teil display-a" in body and "Teil akku-deckel-b" not in body
    assert "kunde@example.com" not in body
    assert client.get("/haendler/ruecksendung/" + "x" * 43 + "/").status_code == 404
    # An order link is not a return link.
    assert client.get(f"/haendler/auftrag/{tokens[a_mail]}/").status_code == 404


@pytest.mark.django_db
def test_an_expired_return_link_is_refused(client, withdrawal, django_capture_on_commit_callbacks):
    (ret,), tokens = merchant_link(withdrawal, django_capture_on_commit_callbacks)
    Return.objects.filter(pk=ret.pk).update(link_expires_at=timezone.now() - dt.timedelta(1))
    token = tokens[ret.fulfilment.merchant.contact_email]
    assert client.get(f"/haendler/ruecksendung/{token}/").status_code == 410
    assert (
        client.post(f"/haendler/ruecksendung/{token}/", {"action": "received"}).status_code == 410
    )
    ret.refresh_from_db()
    assert ret.status == Return.Status.EXPECTED


# --- admin -------------------------------------------------------------------------------


@pytest.mark.django_db
def test_admin_creates_receives_and_refunds_a_return(admin_client, withdrawal, stripe_ok):  # noqa: F811
    o = withdrawal.order
    page = admin_client.get(f"/admin/withdrawals/withdrawalrequest/{withdrawal.pk}/ruecksendung/")
    assert page.status_code == 200
    res = admin_client.post(
        f"/admin/withdrawals/withdrawalrequest/{withdrawal.pk}/ruecksendung/",
        {f"qty-{line(o, 'display-a').pk}": "2", f"qty-{line(o, 'akku-deckel-b').pk}": "0"},
    )
    assert res.status_code == 302
    ret = Return.objects.get()
    url = f"/admin/withdrawals/return/{ret.pk}/bearbeiten/"
    assert admin_client.get(url).status_code == 200
    assert admin_client.post(url, {"action": "refund"}).status_code == 200  # refused: not back
    assert not Refund.objects.exists()
    admin_client.post(url, {"action": "received"})
    assert admin_client.post(url, {"action": "refund"}).status_code == 302
    ret.refresh_from_db()
    assert ret.status == Return.Status.REFUNDED


@pytest.mark.django_db
def test_return_pages_need_the_admin(client, withdrawal):
    assert (
        client.get(
            f"/admin/withdrawals/withdrawalrequest/{withdrawal.pk}/ruecksendung/"
        ).status_code
        == 302
    )
