from django.db import models


class WebhookEvent(models.Model):
    """One row per processed Stripe event. The unique id makes processing idempotent."""

    stripe_event_id = models.CharField(max_length=255, unique=True)
    type = models.CharField(max_length=100)
    received_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.type} {self.stripe_event_id}"


class Payment(models.Model):
    """A confirmed payment for an order, as reported by Stripe."""

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    stripe_payment_intent = models.CharField(max_length=255, unique=True)
    amount_cents = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="EUR")
    status = models.CharField(max_length=20, default="succeeded")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.order} {self.amount_cents} ct"


class Refund(models.Model):
    """Money paid back to the customer through Stripe (ADR 0022). The amount is the
    sum of its lines' frozen sale prices, plus shipping when that is refunded."""

    class Status(models.TextChoices):
        PENDING = "pending", "Wird erstattet"
        SUCCEEDED = "succeeded", "Erstattet"
        FAILED = "failed", "Fehlgeschlagen"
        # Stripe gave the money back to us after the paperwork was done (ADR 0026):
        # the customer is still owed it, by another way.
        MANUAL_DUE = "manual_due", "Manuell zu erstatten"
        MANUAL = "manual", "Manuell erstattet"

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="refunds")
    amount_cents = models.PositiveIntegerField()
    shipping_cents = models.PositiveIntegerField(default=0)
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    stripe_refund_id = models.CharField(max_length=255, blank=True, db_index=True)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Set once the invoice is corrected and the customer told, so it happens only once.
    settled_at = models.DateTimeField(null=True, blank=True)
    # Stripe's failure_reason, e.g. expired_or_canceled_card.
    failure_reason = models.CharField(max_length=50, blank=True)
    failure_notice_sent_at = models.DateTimeField(null=True, blank=True)
    manual_paid_on = models.DateField(null=True, blank=True)
    manual_method = models.CharField(max_length=50, blank=True)
    manual_reference = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(amount_cents__gt=0), name="refund_positive")
        ]

    def __str__(self):
        return f"{self.order} −{self.amount_cents} ct ({self.status})"


class RefundLine(models.Model):
    refund = models.ForeignKey(Refund, on_delete=models.CASCADE, related_name="lines")
    order_line = models.ForeignKey(
        "orders.OrderLine", on_delete=models.PROTECT, related_name="refund_lines"
    )
    qty = models.PositiveIntegerField()
    amount_cents = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(qty__gt=0), name="refundline_qty_positive")
        ]

    def __str__(self):
        return f"{self.qty} × {self.order_line}"
