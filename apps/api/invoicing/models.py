from django.db import models
from django.db.models import Q
from django.utils import timezone


class SellerProfile(models.Model):
    """Klarfon's own company data printed on every invoice. One row (pk=1), admin-edited.

    Which fields are mandatory depends on the legal form (open). Invoicing is blocked
    until name, full address and a tax number or VAT ID are filled in.
    """

    legal_name = models.CharField(max_length=200)
    street = models.CharField(max_length=200, blank=True)
    postal_code = models.CharField(max_length=10, blank=True)
    city = models.CharField(max_length=100, blank=True)
    country = models.CharField(max_length=2, default="DE")
    tax_number = models.CharField(max_length=30, blank=True, help_text="Steuernummer")
    vat_id = models.CharField(max_length=20, blank=True, help_text="USt-IdNr.")
    email = models.EmailField(blank=True)
    register_info = models.CharField(
        max_length=200, blank=True, help_text="e.g. Amtsgericht and HRB, if any"
    )
    managing_directors = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "seller profile"

    def __str__(self):
        return self.legal_name

    @property
    def is_complete(self):
        return all([self.legal_name, self.street, self.postal_code, self.city]) and bool(
            self.tax_number or self.vat_id
        )

    def snapshot(self):
        fields = [
            "legal_name",
            "street",
            "postal_code",
            "city",
            "country",
            "tax_number",
            "vat_id",
            "email",
            "register_info",
            "managing_directors",
        ]
        return {f: getattr(self, f) for f in fields}


class InvoiceSequence(models.Model):
    """Gap-free counter per year. Locked while a number is taken, rolled back with it."""

    year = models.PositiveIntegerField(primary_key=True)
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.year}: {self.last_number}"


class Invoice(models.Model):
    """An issued invoice or cancellation invoice. Immutable once written.

    Immutability is enforced twice: save()/delete() refuse, and a database trigger
    rejects any UPDATE or DELETE (migration 0002).
    """

    class Kind(models.TextChoices):
        INVOICE = "invoice", "Rechnung"
        CANCELLATION = "cancellation", "Stornorechnung"

    number = models.CharField(max_length=30, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.INVOICE)
    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="invoices")
    cancels = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="cancellations"
    )
    # A new invoice after a refund points to the cancelled invoice it replaces (ADR 0022).
    replaces = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="replaced_by"
    )
    issued_at = models.DateTimeField(default=timezone.now)
    seller = models.JSONField()
    buyer = models.JSONField()
    lines = models.JSONField()
    vat_breakdown = models.JSONField()
    net_cents = models.IntegerField()
    vat_cents = models.IntegerField()
    gross_cents = models.IntegerField()
    delivery_note = models.CharField(max_length=200)
    reason = models.CharField(max_length=300, blank=True)
    pdf = models.FileField(upload_to="invoices/")
    pdf_sha256 = models.CharField(max_length=64)

    class Meta:
        ordering = ["-issued_at"]
        constraints = [
            # One original invoice per order; replacements are unique through `replaces`.
            models.UniqueConstraint(
                fields=["order"],
                condition=Q(kind="invoice", replaces__isnull=True),
                name="invoice_one_per_order",
            ),
            models.UniqueConstraint(
                fields=["cancels"],
                condition=Q(cancels__isnull=False),
                name="invoice_cancelled_once",
            ),
            models.CheckConstraint(
                condition=Q(gross_cents=models.F("net_cents") + models.F("vat_cents")),
                name="invoice_gross_equals_net_plus_vat",
            ),
        ]

    def __str__(self):
        return self.number

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Invoices are immutable. Issue a cancellation instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Invoices are immutable and are never deleted.")
