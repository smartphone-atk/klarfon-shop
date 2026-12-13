import secrets

from django.db import models


def new_reference():
    return "WR-" + secrets.token_hex(4).upper()


class WithdrawalRequest(models.Model):
    """A declaration of withdrawal received through the online button (§356a BGB).

    Kept as submitted. Linking it to an order is a convenience for the team; a
    declaration counts even when no order matches.
    """

    reference = models.CharField(max_length=20, unique=True, default=new_reference)
    received_at = models.DateTimeField(auto_now_add=True)
    name = models.CharField(max_length=200)
    email = models.EmailField()
    order_number = models.CharField(max_length=30, blank=True)
    message = models.TextField(blank=True)
    order = models.ForeignKey(
        "orders.Order", null=True, blank=True, on_delete=models.PROTECT, related_name="withdrawals"
    )
    handled = models.BooleanField(default=False)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.reference} ({self.order_number or 'ohne Bestellnummer'})"


class ReturnPolicy(models.Model):
    """One row (pk=1), edited in the admin: where withdrawn parts go back (ADR 0027).
    Each merchant can override the destination."""

    class Destination(models.TextChoices):
        MERCHANT = "merchant", "An den jeweiligen Händler"
        KLARFON = "klarfon", "An Klarfon"

    default_destination = models.CharField(
        "Rücksendung standardmäßig",
        max_length=10,
        choices=Destination.choices,
        default=Destination.KLARFON,
    )
    klarfon_address = models.TextField(
        "Rücksendeadresse Klarfon",
        blank=True,
        help_text="Name, Straße, PLZ und Ort, eine Angabe pro Zeile.",
    )

    class Meta:
        verbose_name = verbose_name_plural = "Rücksendungs-Einstellung"

    def __str__(self):
        return self.get_default_destination_display()

    @classmethod
    def current(cls):
        return cls.objects.get_or_create(pk=1)[0]


class Return(models.Model):
    """Parts of one shipment the customer sends back after a withdrawal. Destination
    and address are frozen when the return is announced."""

    class Status(models.TextChoices):
        EXPECTED = "expected", "Erwartet"
        RECEIVED = "received", "Ware erhalten"
        REFUNDED = "refunded", "Erstattet"

    withdrawal = models.ForeignKey(
        WithdrawalRequest, on_delete=models.PROTECT, related_name="returns"
    )
    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="returns")
    fulfilment = models.ForeignKey(
        "orders.Fulfilment", on_delete=models.PROTECT, related_name="returns"
    )
    destination = models.CharField(max_length=10, choices=ReturnPolicy.Destination.choices)
    address = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.EXPECTED)
    created_at = models.DateTimeField(auto_now_add=True)
    received_at = models.DateTimeField(null=True, blank=True)
    received_by = models.CharField(max_length=100, blank=True)
    proof = models.CharField(
        "Rücksendenachweis", max_length=200, blank=True, help_text="e.g. a tracking number"
    )
    refund = models.ForeignKey(
        "payments.Refund", null=True, blank=True, on_delete=models.PROTECT, related_name="returns"
    )
    # Merchant link to confirm receipt: sha256 of the token, never the token.
    access_token_hash = models.CharField(max_length=64, blank=True, db_index=True)
    link_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Rücksendung"
        verbose_name_plural = "Rücksendungen"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.withdrawal.reference} / {self.fulfilment.merchant}"


class ReturnLine(models.Model):
    ret = models.ForeignKey(Return, on_delete=models.CASCADE, related_name="lines")
    order_line = models.ForeignKey(
        "orders.OrderLine", on_delete=models.PROTECT, related_name="return_lines"
    )
    qty = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(qty__gt=0), name="returnline_qty_positive")
        ]

    def __str__(self):
        return f"{self.qty} × {self.order_line}"
