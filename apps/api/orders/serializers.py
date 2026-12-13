from rest_framework import serializers

from .models import Order


class GuestOrderSerializer(serializers.ModelSerializer):
    """What a guest sees with the access code: no email, address or merchant data."""

    lines = serializers.SerializerMethodField()
    shipments = serializers.SerializerMethodField()
    items_gross_cents = serializers.IntegerField(source="gross_cents")
    total_cents = serializers.IntegerField()
    invoice_number = serializers.SerializerMethodField()
    refunded_cents = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "number",
            "status",
            "created_at",
            "lines",
            "items_gross_cents",
            "shipping_cents",
            "total_cents",
            "shipments",
            "invoice_number",
            "refunded_cents",
        ]

    def get_lines(self, order):
        return [
            {
                "title": line.title,
                "qty": line.qty,
                "unit_gross_cents": line.unit_gross_cents,
                "line_gross_cents": line.line_gross_cents,
            }
            for line in order.lines.order_by("pk")
        ]

    def get_shipments(self, order):
        return [
            {"status": f.status, "carrier": f.carrier, "tracking_number": f.tracking_number}
            for f in order.fulfilments.order_by("pk")
        ]

    def get_invoice_number(self, order):
        from invoicing.services import invoice_in_force

        inv = invoice_in_force(order)
        return inv.number if inv else None

    def get_refunded_cents(self, order):
        from django.db.models import Sum

        from payments.refunds import REFUNDED

        done = order.refunds.filter(status__in=REFUNDED).aggregate(n=Sum("amount_cents"))["n"]
        return done or 0
