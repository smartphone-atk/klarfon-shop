from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from notifications.services import send_shipment_notice
from orders.models import Fulfilment
from orders.services import transition_fulfilment

from .ratelimit import rate_limited
from .services import alert_team, email_context, find_fulfilment

FS = Fulfilment.Status
OPEN = {FS.AWAITING_MERCHANT, FS.CONFIRMED}


def _private(response):
    response["X-Robots-Tag"] = "noindex, nofollow"
    # same-origin, not no-referrer: with no-referrer browsers send "Origin: null" on form
    # posts and Django rightly rejects them. Other sites still never see the link.
    response["Referrer-Policy"] = "same-origin"
    response["Cache-Control"] = "no-store"
    return response


def _render(request, f, status=200, error=""):
    context = email_context(f, token=None)
    context.update(editable=f.status in OPEN, error=error, status_label=f.get_status_display())
    return _private(render(request, "merchants/fulfilment.html", context, status=status))


@rate_limited
def fulfilment_page(request, token):
    """The merchant's view of exactly one fulfilment, found only by its link token."""
    f = find_fulfilment(token)
    if f is None:
        raise Http404
    if f.link_expires_at and timezone.now() >= f.link_expires_at:
        return _private(render(request, "merchants/expired.html", status=410))
    if request.method != "POST":
        return _render(request, f)
    if f.status not in OPEN:
        return _render(request, f, status=409, error="Dieser Auftrag ist abgeschlossen.")

    action = request.POST.get("action")
    if action == "confirm":
        if f.status == FS.AWAITING_MERCHANT:
            transition_fulfilment(f, FS.CONFIRMED, actor_label="merchant")
    elif action == "ship":
        carrier = request.POST.get("carrier", "").strip()[:50]
        tracking = request.POST.get("tracking_number", "").strip()[:100]
        if not carrier or not tracking:
            return _render(
                request,
                f,
                status=400,
                error="Bitte Versanddienstleister und Sendungsnummer angeben.",
            )
        with transaction.atomic():
            Fulfilment.objects.filter(pk=f.pk).update(carrier=carrier, tracking_number=tracking)
            if f.status == FS.AWAITING_MERCHANT:
                transition_fulfilment(f, FS.CONFIRMED, actor_label="merchant")
            transition_fulfilment(f, FS.SHIPPED, actor_label="merchant")
            send_shipment_notice(f)  # after commit
    elif action == "reject":
        reason = request.POST.get("reason", "").strip()[:500]
        if not reason:
            return _render(request, f, status=400, error="Bitte einen Grund angeben.")
        with transaction.atomic():
            Fulfilment.objects.filter(pk=f.pk).update(rejection_reason=reason)
            transition_fulfilment(f, FS.REJECTED, actor_label="merchant")
            f.refresh_from_db()
            alert_team(f, f"abgelehnt von {f.merchant.name}: {reason}")
    else:
        return _render(request, f, status=400, error="Unbekannte Aktion.")
    return redirect(request.path)


@rate_limited
def return_page(request, token):
    """The merchant's view of one return after a withdrawal (ADR 0027), by its token."""
    from withdrawals.models import Return
    from withdrawals.returns import find_return, mark_received, return_context

    ret = find_return(token)
    if ret is None:
        raise Http404
    if ret.link_expires_at and timezone.now() >= ret.link_expires_at:
        return _private(render(request, "merchants/expired.html", status=410))
    if request.method == "POST" and request.POST.get("action") == "received":
        ret = mark_received(ret, actor_label="merchant")
    context = return_context(ret)
    context.update(open=ret.status == Return.Status.EXPECTED, status_label=ret.get_status_display())
    return _private(render(request, "merchants/return.html", context))
