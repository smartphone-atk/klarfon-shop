import hashlib
import json
import logging

from django.conf import settings

from pricing.services import sellable_parts

from .models import MerchantSyncState
from .payload import build_product_input, product_input_name

log = logging.getLogger(__name__)
API = "https://merchantapi.googleapis.com/products/v1"
SCOPE = "https://www.googleapis.com/auth/content"


def missing_settings():
    names = ["MERCHANT_ACCOUNT_ID", "MERCHANT_DATA_SOURCE_ID", "GOOGLE_APPLICATION_CREDENTIALS"]
    return [n for n in names if not getattr(settings, n, "")]


def google_session():
    """Authorized HTTP session from the service account key file (never in the repo)."""
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_file(
        settings.GOOGLE_APPLICATION_CREDENTIALS, scopes=[SCOPE]
    )
    return AuthorizedSession(creds)


def _hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def sync(session=None, dry_run=False):
    """Send new and changed sellable products, delete ones that are no longer sellable."""
    account = settings.MERCHANT_ACCOUNT_ID
    data_source = f"accounts/{account}/dataSources/{settings.MERCHANT_DATA_SOURCE_ID}"
    report = {"inserted": 0, "unchanged": 0, "deleted": 0, "skipped_no_image": [], "errors": []}
    states = {s.offer_id: s for s in MerchantSyncState.objects.all()}
    current = set()
    for part in sellable_parts().prefetch_related("images").order_by("slug"):
        if not part.images.exists():
            report["skipped_no_image"].append(part.slug)
            continue
        current.add(part.slug)
        payload = build_product_input(part)
        digest = _hash(payload)
        state = states.get(part.slug)
        if state and state.payload_hash == digest:
            report["unchanged"] += 1
            continue
        report["inserted"] += 1
        if dry_run:
            continue
        res = session.post(
            f"{API}/accounts/{account}/productInputs:insert",
            params={"dataSource": data_source},
            json=payload,
            timeout=30,
        )
        if 200 <= res.status_code < 300:
            MerchantSyncState.objects.update_or_create(
                offer_id=part.slug, defaults={"payload_hash": digest}
            )
        else:
            report["inserted"] -= 1
            report["errors"].append(part.slug)
            log.error(
                "Merchant API insert %s failed: %s %s", part.slug, res.status_code, res.text[:500]
            )
    for offer_id, state in states.items():
        if offer_id in current:
            continue
        report["deleted"] += 1
        if dry_run:
            continue
        res = session.delete(
            f"{API}/{product_input_name(offer_id)}", params={"dataSource": data_source}, timeout=30
        )
        if 200 <= res.status_code < 300 or res.status_code == 404:
            state.delete()
        else:
            report["deleted"] -= 1
            report["errors"].append(offer_id)
            log.error("Merchant API delete %s failed: %s", offer_id, res.status_code)
    return report
