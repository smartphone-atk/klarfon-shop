from django.db import models


class MerchantSyncState(models.Model):
    """What was last sent to Merchant Center for one product, to skip unchanged ones."""

    offer_id = models.CharField(max_length=200, unique=True)
    payload_hash = models.CharField(max_length=64)
    synced_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.offer_id
