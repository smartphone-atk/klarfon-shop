from django.conf import settings
from django.db import models
from django.db.models import Q


class MerchantPayout(models.Model):
    """A payout to a merchant for one month (ADR 0025). The amounts are frozen when it
    is recorded; later changes to that month show as a difference on the statement."""

    merchant = models.ForeignKey(
        "catalog.Merchant", on_delete=models.PROTECT, related_name="payouts"
    )
    year = models.PositiveIntegerField()
    month = models.PositiveSmallIntegerField()
    net_cents = models.IntegerField()
    vat_cents = models.IntegerField()
    gross_cents = models.IntegerField()
    paid_on = models.DateField()
    reference = models.CharField(max_length=100, help_text="e.g. the bank transfer reference")
    recorded_at = models.DateTimeField(auto_now_add=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True
    )

    class Meta:
        ordering = ["-year", "-month", "merchant__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["merchant", "year", "month"], name="payout_one_per_merchant_month"
            ),
            models.CheckConstraint(
                condition=Q(month__gte=1, month__lte=12), name="payout_month_1_to_12"
            ),
            models.CheckConstraint(
                condition=Q(gross_cents=models.F("net_cents") + models.F("vat_cents")),
                name="payout_gross_is_net_plus_vat",
            ),
        ]

    def __str__(self):
        return f"{self.merchant} {self.month:02d}/{self.year}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("A recorded payout is never edited.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Recorded payouts are kept for the books.")
