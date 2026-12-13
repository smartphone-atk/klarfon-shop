from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import Func, Q


class DateRange(Func):
    function = "DATERANGE"
    output_field = DateRangeField()


def _validity():
    # Both ends inclusive; an empty valid_to means open-ended.
    return DateRange("valid_from", "valid_to", RangeBoundary(inclusive_upper=True))


class PurchaseTerms(models.Model):
    """What Klarfon pays a merchant per unit sold.

    No part = the merchant's default. A part = an override for that part.
    """

    class Kind(models.TextChoices):
        PERCENT = "percent", "Prozent vom Nettoverkaufspreis"
        FIXED = "fixed", "Festbetrag pro Stück"

    merchant = models.ForeignKey(
        "catalog.Merchant", on_delete=models.PROTECT, related_name="purchase_terms"
    )
    part = models.ForeignKey(
        "catalog.Part",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_terms",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.PositiveIntegerField(
        help_text="Percent: basis points (6000 = 60 %). Fixed: cents per unit."
    )
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True, help_text="Inclusive. Empty = open.")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name_plural = "purchase terms"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind="fixed") | Q(value__lte=10000),
                name="purchaseterms_percent_max_100",
            ),
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=models.F("valid_from")),
                name="purchaseterms_valid_range",
            ),
            ExclusionConstraint(
                name="purchaseterms_no_overlap_default",
                expressions=[
                    ("merchant", RangeOperators.EQUAL),
                    (_validity(), RangeOperators.OVERLAPS),
                ],
                condition=Q(part__isnull=True),
                violation_error_message="Overlapping default terms for this merchant.",
            ),
            ExclusionConstraint(
                name="purchaseterms_no_overlap_part",
                expressions=[
                    ("merchant", RangeOperators.EQUAL),
                    ("part", RangeOperators.EQUAL),
                    (_validity(), RangeOperators.OVERLAPS),
                ],
                condition=Q(part__isnull=False),
                violation_error_message="Overlapping terms for this merchant and part.",
            ),
        ]

    def __str__(self):
        scope = self.part or "Standard"
        amount = f"{self.value / 100:g} %" if self.kind == self.Kind.PERCENT else f"{self.value} ct"
        return f"{self.merchant} / {scope}: {amount} ab {self.valid_from}"
