"""Open items for late refund failures and withdrawal returns (ADR 0023, 0026, 0027)."""

import datetime as dt

import pytest

from orders.attention import GROUPS, needs_attention
from tests.test_late_refund_failure import fail_later, returned  # noqa: F401  (fixtures)
from tests.test_refunds import line, order, seller, settle, stripe_ok  # noqa: F401
from tests.test_withdrawal_returns import policy, shipped, withdrawal  # noqa: F401
from withdrawals.models import WithdrawalRequest
from withdrawals.returns import create_returns, mark_received, note_proof, refund_return


def pks(items):
    return [x.pk for x in items]


@pytest.mark.django_db
def test_every_new_group_has_a_label():
    keys = [k for k, _ in GROUPS]
    for key in ("refunds_manual_due", "returns_ready", "withdrawals_open", "returns_expected"):
        assert key in keys


@pytest.mark.django_db
def test_a_late_refund_failure_waits_for_the_manual_refund(
    client,
    webhook_secret,
    returned,  # noqa: F811
    admin_user,
):
    from payments.refunds import record_manual_refund

    fail_later(client, returned)
    assert pks(needs_attention()["refunds_manual_due"]) == [returned.pk]
    returned.refresh_from_db()
    paid_on = dt.date(2026, 11, 4)
    record_manual_refund(returned, paid_on=paid_on, method="Überweisung", reference="R")
    assert needs_attention()["refunds_manual_due"] == []


@pytest.mark.django_db
def test_withdrawal_without_return_is_open_until_a_return_exists(withdrawal):  # noqa: F811
    loose = WithdrawalRequest.objects.create(name="X", email="x@example.com")
    assert set(pks(needs_attention()["withdrawals_open"])) == {withdrawal.pk, loose.pk}
    create_returns(withdrawal, [(line(withdrawal.order, "display-a"), 1)])
    assert pks(needs_attention()["withdrawals_open"]) == [loose.pk]
    WithdrawalRequest.objects.filter(pk=loose.pk).update(handled=True)
    assert needs_attention()["withdrawals_open"] == []


@pytest.mark.django_db
def test_returns_move_from_expected_to_ready_to_done(withdrawal, stripe_ok):  # noqa: F811
    o = withdrawal.order
    ret_a, ret_b = sorted(
        create_returns(withdrawal, [(line(o, "display-a"), 1), (line(o, "akku-deckel-b"), 1)]),
        key=lambda r: r.pk,
    )
    found = needs_attention()
    assert set(pks(found["returns_expected"])) == {ret_a.pk, ret_b.pk}
    assert found["returns_ready"] == []
    mark_received(ret_a)
    note_proof(ret_b, "DHL 123")
    found = needs_attention()
    assert found["returns_expected"] == []
    assert set(pks(found["returns_ready"])) == {ret_a.pk, ret_b.pk}
    refund_return(ret_a)
    assert pks(needs_attention()["returns_ready"]) == [ret_b.pk]


@pytest.mark.django_db
def test_open_items_page_lists_and_links_the_new_groups(admin_client, withdrawal):  # noqa: F811
    loose = WithdrawalRequest.objects.create(name="X", email="x@example.com")
    (ret,) = create_returns(withdrawal, [(line(withdrawal.order, "display-a"), 1)])
    body = admin_client.get("/admin/offen/").content.decode()
    assert f"/admin/withdrawals/return/{ret.pk}/bearbeiten/" in body
    assert loose.reference in body  # no order: shown by its reference
    assert f"/admin/withdrawals/withdrawalrequest/{loose.pk}/change/" in body
    assert "Erstatten bis" in body
    start = admin_client.get("/admin/").content.decode()
    assert "Rücksendung" in start
