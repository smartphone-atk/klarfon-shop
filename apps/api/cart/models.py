from django.db import models
from django.db.models import Q


class Cart(models.Model):
    """A guest cart. The browser holds a random token in a cookie; we store its hash."""

    token_hash = models.CharField(max_length=64, unique=True)
    # The latest pending order placed from this cart; emptied when that order is paid.
    order = models.ForeignKey(
        "orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Cart {self.pk}"


class CartLine(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="lines")
    part = models.ForeignKey("catalog.Part", on_delete=models.CASCADE)
    qty = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cart", "part"], name="cartline_one_per_part"),
            models.CheckConstraint(condition=Q(qty__gte=1, qty__lte=20), name="cartline_qty_1_20"),
        ]

    def __str__(self):
        return f"{self.qty} x {self.part}"
