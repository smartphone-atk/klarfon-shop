"""Error reports to Sentry, EU region (ADR 0014). Reports carry the error and the path,
never personal data or guest access codes: the order link has ?code= in its query."""

import sentry_sdk

DROP_HEADERS = {"cookie", "referer", "authorization", "x-forwarded-for", "x-klarfon-client-ip"}


def _strip(url):
    return url.split("?", 1)[0].split("#", 1)[0] if isinstance(url, str) else url


def scrub_event(event, hint):
    request = event.get("request")
    if request:
        for key in ("query_string", "cookies", "data", "env"):
            request.pop(key, None)
        request["url"] = _strip(request.get("url"))
        if "headers" in request:
            request["headers"] = {
                k: v for k, v in request["headers"].items() if k.lower() not in DROP_HEADERS
            }
    if "transaction" in event:
        event["transaction"] = _strip(event["transaction"])
    return event


OFF = {"mode": "off"}

# What the SDK may collect by itself: nothing about the visitor or the request beyond
# the path and the error. scrub_event is the second line of defence.
DATA_COLLECTION = {
    "user_info": False,
    "cookies": OFF,
    "http_headers": {"request": OFF},
    "http_bodies": [],
    "url_query_params": OFF,
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
}


def init(**options):
    sentry_sdk.init(
        data_collection=DATA_COLLECTION,
        traces_sample_rate=0,
        before_send=scrub_event,
        **options,
    )
