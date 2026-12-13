import secrets

from django.db import models
from django.db.models import Q
from django.utils import timezone


def new_order_number():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "KF-" + "".join(secrets.choice(alphabet) for _ in range(8))


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = "pending_payment", "Zahlung offen"
        PAID = "paid", "Bezahlt"
        COMPLETED = "completed", "Abgeschlossen"
        CANCELLED = "cancelled", "Storniert"

    number = models.CharField(max_length=20, unique=True, default=new_order_number)
    email = models.EmailField()
    locale = models.CharField(max_length=5, default="de")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT)
    currency = models.CharField(max_length=3, default="EUR")
    gross_cents = models.PositiveIntegerField(default=0)
    net_cents = models.PositiveIntegerField(default=0)
    vat_cents = models.PositiveIntegerField(default=0)
    shipping_cents = models.PositiveIntegerField(default=0)
    shipping_address = models.JSONField(null=True, blank=True)
    billing_address = models.JSONField(null=True, blank=True)
    # Legal texts in force when the order was placed (sent in the confirmation).
    agb_version = models.ForeignKey(
        "content.LegalPageVersion",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    withdrawal_version = models.ForeignKey(
        "content.LegalPageVersion",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    # Set when the confirmation email is scheduled, so repeat events send it once.
    confirmation_sent_at = models.DateTimeField(null=True, blank=True)
    # sha256 of the guest access code; the code itself is only in the customer's link.
    access_token_hash = models.CharField(max_length=64, blank=True)
    stripe_session_id = models.CharField(max_length=255, blank=True, db_index=True)
    # The guest cart this order was placed from; its ordered lines go once it is paid.
    cart = models.ForeignKey(
        "cart.Cart", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    stripe_payment_intent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(gross_cents=models.F("net_cents") + models.F("vat_cents")),
                name="order_gross_equals_net_plus_vat",
            ),
        ]

    def __str__(self):
        return self.number

    @property
    def total_cents(self):
        return self.gross_cents + self.shipping_cents


class Fulfilment(models.Model):
    class Status(models.TextChoices):
        AWAITING_MERCHANT = "awaiting_merchant", "Wartet auf Bestätigung"
        CONFIRMED = "confirmed", "Bestätigt"
        SHIPPED = "shipped", "Versendet"
        REJECTED = "rejected", "Abgelehnt"
        TIMED_OUT = "timed_out", "Frist abgelaufen"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="fulfilments")
    merchant = models.ForeignKey(
        "catalog.Merchant", on_delete=models.PROTECT, related_name="fulfilments"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.AWAITING_MERCHANT
    )
    created_at = models.DateTimeField(default=timezone.now)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    carrier = models.CharField(max_length=50, blank=True)
    tracking_number = models.CharField(max_length=100, blank=True)
    rejection_reason = models.CharField(max_length=500, blank=True)
    # Merchant magic link: sha256 of the token in the merchant's email, never the token.
    access_token_hash = models.CharField(max_length=64, blank=True, db_index=True)
    link_expires_at = models.DateTimeField(null=True, blank=True)
    notified_at = models.DateTimeField(null=True, blank=True)
    reminded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "merchant"], name="fulfilment_one_per_order_merchant"
            ),
        ]

    def __str__(self):
        return f"{self.order.number} / {self.merchant}"


class OrderLine(models.Model):
    """Frozen snapshot of what was sold. Never recalculated after creation."""

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="lines")
    fulfilment = models.ForeignKey(
        Fulfilment, on_delete=models.PROTECT, null=True, blank=True, related_name="lines"
    )
    part = models.ForeignKey("catalog.Part", on_delete=models.PROTECT)
    offer = models.ForeignKey("catalog.Offer", on_delete=models.PROTECT)
    qty = models.PositiveIntegerField()
    title = models.CharField(max_length=300)
    unit_gross_cents = models.PositiveIntegerField()
    vat_rate_bp = models.PositiveIntegerField()
    quality_grade = models.PositiveSmallIntegerField()
    # Filled by the purchase-price resolver (session 2).
    purchase_unit_cents = models.PositiveIntegerField(null=True, blank=True)
    purchase_rule_ref = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(qty__gte=1), name="orderline_qty_positive"),
        ]

    def __str__(self):
        return f"{self.qty} x {self.title}"

    @property
    def line_gross_cents(self):
        return self.unit_gross_cents * self.qty


class ShippingPolicy(models.Model):
    """One row (pk=1), edited in the admin. Fee per order, optionally free from an amount."""

    fee_cents = models.PositiveIntegerField(default=0)
    free_from_cents = models.PositiveIntegerField(
        null=True, blank=True, help_text="Items total (gross) from which shipping is free."
    )

    class Meta:
        verbose_name_plural = "shipping policy"

    def __str__(self):
        return f"Versand {self.fee_cents} ct"

    @classmethod
    def current(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def shipping_for(self, items_gross_cents):
        if items_gross_cents <= 0:
            return 0
        if self.free_from_cents is not None and items_gross_cents >= self.free_from_cents:
            return 0
        return self.fee_cents


class FulfilmentPolicy(models.Model):
    """One row (pk=1), edited in the admin: merchant deadlines and link lifetime."""

    reminder_after_hours = models.PositiveIntegerField(default=12)
    timeout_after_hours = models.PositiveIntegerField(default=24)
    link_valid_days = models.PositiveIntegerField(default=14)

    class Meta:
        verbose_name_plural = "fulfilment policy"

    def __str__(self):
        return (
            f"Erinnerung nach {self.reminder_after_hours} h, "
            f"Frist {self.timeout_after_hours} h, Link {self.link_valid_days} Tage"
        )

    @classmethod
    def current(cls):
        return cls.objects.get_or_create(pk=1)[0]
