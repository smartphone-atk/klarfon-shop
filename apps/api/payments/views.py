import json
import logging

import stripe
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from cart.services import get_cart, summarize
from notifications.services import alert_team
from orders.models import Order
from orders.services import OrderError, create_pending_order, issue_access_code, transition_order

from . import stripe_client
from .webhooks import handle_event

log = logging.getLogger(__name__)


class CheckoutSerializer(serializers.Serializer):
    email = serializers.EmailField()


class CheckoutView(APIView):
    """Turn the guest cart into a pending order and open a Stripe Checkout session."""

    def post(self, request):
        data = CheckoutSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        cart = get_cart(request)
        summary = summarize(cart)
        if not summary["checkout_ready"]:
            return Response({"detail": "Cart is empty or has unavailable lines."}, status=400)
        items = [(line.part, line.qty) for line in cart.lines.select_related("part").order_by("pk")]
        try:
            with transaction.atomic():
                order = create_pending_order(data.validated_data["email"], items)
                order.cart = cart
                order.save(update_fields=["cart"])
                code = issue_access_code(order)
        except OrderError as exc:
            return Response({"detail": str(exc)}, status=400)

        try:
            session = stripe_client.create_checkout_session(
                order=order, idempotency_key=f"checkout-{order.number}", access_code=code
            )
        except stripe.StripeError:
            log.exception("Checkout session failed for order %s", order.number)
            # Nothing can pay this order: cancel it now. The cart stays for a retry.
            transition_order(order, Order.Status.CANCELLED, actor_label="checkout")
            return Response(
                {"detail": "Payment provider unavailable"}, status=status.HTTP_502_BAD_GATEWAY
            )
        order.stripe_session_id = session["id"]
        order.save(update_fields=["stripe_session_id"])
        cart.order = order
        cart.save(update_fields=["order", "updated_at"])
        return Response({"order_number": order.number, "checkout_url": session["url"]}, status=201)


@csrf_exempt
@require_POST
def stripe_webhook(request):
    if not settings.STRIPE_WEBHOOK_SECRET:
        log.error("STRIPE_WEBHOOK_SECRET is not configured")
        return HttpResponse(status=500)
    payload = request.body  # raw bytes, required for signature verification
    try:
        stripe_client.verify_event(payload, request.headers.get("Stripe-Signature", ""))
    except (stripe.SignatureVerificationError, ValueError):
        return HttpResponse(status=400)
    event = json.loads(payload)
    try:
        result = handle_event(event)
    except Exception:
        # Rolled back, so the event is not marked as handled and Stripe retries it.
        log.exception("Stripe webhook %s failed", event.get("id"))
        alert_team(
            "Stripe-Webhook fehlgeschlagen",
            f"Ereignis {event.get('id')} ({event.get('type')}) konnte nicht verarbeitet "
            "werden. Stripe versucht es erneut. Details im Fehler-Tracking.",
        )
        return HttpResponse(status=500)
    log.info("Stripe webhook handled: %s", result)
    return HttpResponse(status=200)
