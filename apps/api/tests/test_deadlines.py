import datetime as dt

import pytest
from django.core import mail
from django.utils import timezone

from merchants.services import notify_new_fulfilments, process_deadlines
from orders.models import Fulfilment, FulfilmentPolicy
from orders.services import create_pending_order, mark_paid_and_split


@pytest.fixture
def fulfilment(two_parts, django_capture_on_commit_callbacks, settings):
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    a, _ = two_parts
    order = create_pending_order("kunde@example.com", [(a, 1)])
    with django_capture_on_commit_callbacks(execute=True):
        mark_paid_and_split(order)
        notify_new_fulfilments(order)
    mail.outbox.clear()
    return order.fulfilments.get()


def run_at(hours_after, f, capture):
    with capture(execute=True):
        return process_deadlines(now=f.created_at + dt.timedelta(hours=hours_after))


@pytest.mark.django_db
def test_policy_defaults():
    policy = FulfilmentPolicy.current()
    assert (policy.reminder_after_hours, policy.timeout_after_hours, policy.link_valid_days) == (
        12,
        24,
        14,
    )


@pytest.mark.django_db
def test_nothing_happens_before_the_reminder_time(fulfilment, django_capture_on_commit_callbacks):
    run_at(11, fulfilment, django_capture_on_commit_callbacks)
    assert mail.outbox == []


@pytest.mark.django_db
def test_one_reminder_after_12_hours(fulfilment, django_capture_on_commit_callbacks):
    run_at(12, fulfilment, django_capture_on_commit_callbacks)
    run_at(13, fulfilment, django_capture_on_commit_callbacks)
    assert [m.to for m in mail.outbox] == [["a@example.com"]]
    assert "Erinnerung" in mail.outbox[0].subject
    fulfilment.refresh_from_db()
    assert fulfilment.reminded_at is not None
    assert fulfilment.status == "awaiting_merchant"


@pytest.mark.django_db
def test_timeout_after_24_hours_alerts_the_team(fulfilment, django_capture_on_commit_callbacks):
    run_at(24, fulfilment, django_capture_on_commit_callbacks)
    fulfilment.refresh_from_db()
    assert fulfilment.status == "timed_out"
    assert ["team@klarfon.example"] in [m.to for m in mail.outbox]
    # The order is not cancelled automatically.
    assert fulfilment.order.status == "paid"


@pytest.mark.django_db
def test_confirmed_fulfilments_are_left_alone(fulfilment, django_capture_on_commit_callbacks):
    Fulfilment.objects.filter(pk=fulfilment.pk).update(status="confirmed")
    run_at(48, fulfilment, django_capture_on_commit_callbacks)
    fulfilment.refresh_from_db()
    assert fulfilment.status == "confirmed"
    assert mail.outbox == []


@pytest.mark.django_db
def test_unsent_notification_is_retried(fulfilment, django_capture_on_commit_callbacks):
    Fulfilment.objects.filter(pk=fulfilment.pk).update(notified_at=None)
    run_at(1, fulfilment, django_capture_on_commit_callbacks)
    assert [m.to for m in mail.outbox] == [["a@example.com"]]
    fulfilment.refresh_from_db()
    assert fulfilment.notified_at is not None


@pytest.mark.django_db
def test_policy_values_are_used(fulfilment, django_capture_on_commit_callbacks):
    FulfilmentPolicy.objects.filter(pk=1).update(reminder_after_hours=2, timeout_after_hours=4)
    run_at(2, fulfilment, django_capture_on_commit_callbacks)
    assert len(mail.outbox) == 1
    run_at(4, fulfilment, django_capture_on_commit_callbacks)
    fulfilment.refresh_from_db()
    assert fulfilment.status == "timed_out"


@pytest.mark.django_db
def test_command_runs(fulfilment):
    from django.core.management import call_command

    call_command("process_fulfilment_deadlines")  # now = real time: nothing due yet
    fulfilment.refresh_from_db()
    assert fulfilment.status == "awaiting_merchant"
    assert timezone.now() - fulfilment.created_at < dt.timedelta(minutes=5)
