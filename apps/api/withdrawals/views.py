import logging

from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from merchants.ratelimit import limit
from notifications.mail import send_templated
from notifications.services import alert_team
from orders.models import Order

from .models import WithdrawalRequest

log = logging.getLogger(__name__)


class DeclarationSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    email = serializers.EmailField()
    order_number = serializers.CharField(max_length=30, required=False, allow_blank=True)
    message = serializers.CharField(max_length=2000, required=False, allow_blank=True)


@method_decorator(limit("WITHDRAWAL_RATE", "withdrawal", json=True), name="post")
class WithdrawalView(APIView):
    """Second step of the withdrawal button: the confirmed declaration."""

    def post(self, request):
        data = DeclarationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        d = data.validated_data
        number = d.get("order_number", "").strip().upper()
        order = Order.objects.filter(number=number, email__iexact=d["email"]).first()
        with transaction.atomic():
            req = WithdrawalRequest.objects.create(
                name=d["name"],
                email=d["email"],
                order_number=number,
                message=d.get("message", ""),
                order=order,
            )
            context = {"req": req, "received": timezone.localtime(req.received_at)}

            def confirm():
                try:
                    send_templated(
                        "withdrawals/email/confirmation",
                        f"Eingangsbestätigung Ihres Widerrufs {req.reference}",
                        req.email,
                        context,
                    )
                except Exception:
                    # The declaration is stored; the team alert below still goes out.
                    log.exception("Withdrawal confirmation failed for %s", req.reference)

            transaction.on_commit(confirm)
            alert_team(
                f"Widerruf {req.reference} eingegangen",
                f"Bestellung: {number or '-'} ({'zugeordnet' if order else 'nicht zugeordnet'})"
                f"\nName: {req.name}\nE-Mail: {req.email}\nNachricht: {req.message or '-'}",
            )
        return Response({"reference": req.reference, "received_at": req.received_at}, status=201)
