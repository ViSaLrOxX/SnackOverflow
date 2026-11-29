from __future__ import annotations

import hashlib
import hmac
import logging
import time
from urllib.parse import quote, urlencode

import httpx

from .. import datalog
from ..config import settings
from ..db import Organisation

log = logging.getLogger(__name__)
API = "https://api.stripe.com"
TOLERANCE = 300
PAID = ("active", "trialing")
ENDED = ("canceled", "incomplete_expired")
EVENTS = ("checkout.session.completed", "checkout.session.async_payment_succeeded",
          "customer.subscription.updated", "customer.subscription.deleted")
FAILED = "Stripe did not accept the request. Check the server's Stripe settings."


class BillingError(Exception):
    pass


def configured() -> bool:
    return bool(settings.stripe_secret_key and settings.stripe_price_id and settings.stripe_webhook_secret
                and not settings.offline_only)


def paid(org: Organisation) -> bool:
    return org.subscription_status in PAID


def unfinished(org: Organisation) -> bool:
    return bool(org.stripe_subscription_id) and org.subscription_status not in ENDED


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.stripe_secret_key}"}


async def _post(path: str, data: dict[str, str], purpose: str, once: str | None = None) -> str:
    await datalog.record("stripe", purpose, len(urlencode(data).encode()))
    try:
        async with httpx.AsyncClient(base_url=API, timeout=20) as client:
            headers = {**_headers(), **({"Idempotency-Key": once} if once else {})}
            response = await client.post(path, data=data, headers=headers)
        response.raise_for_status()
        url = str(response.json()["url"])
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        log.warning("Stripe %s failed (%s)", purpose, type(e).__name__)
        raise BillingError(FAILED) from e
    if not url.startswith("https://"):
        raise BillingError(FAILED)
    return url


async def checkout(org: Organisation) -> str:
    back = f"{settings.base_url}/#/org"
    data = {"mode": "subscription", "line_items[0][price]": settings.stripe_price_id, "line_items[0][quantity]": "1",
            "success_url": back, "cancel_url": back, "client_reference_id": org.id, "metadata[org_id]": org.id,
            "subscription_data[metadata][org_id]": org.id}
    if org.stripe_customer_id:
        data["customer"] = org.stripe_customer_id
    once = hashlib.sha256(f"{urlencode(data)}|{org.billing_event_at}|{int(time.time() // 3600)}".encode()).hexdigest()
    return await _post("/v1/checkout/sessions", data, "organisation checkout", once)


async def portal(org: Organisation) -> str:
    return await _post("/v1/billing_portal/sessions",
                       {"customer": org.stripe_customer_id or "", "return_url": f"{settings.base_url}/#/org"},
                       "organisation billing portal")


def verify(payload: bytes, header: str, secret: str, at: float | None = None) -> bool:
    pairs = [part.strip().split("=", 1) for part in header.split(",") if "=" in part]
    stamp = next((value for key, value in pairs if key == "t"), "")
    if not (secret and stamp.isascii() and stamp.isdigit()):
        return False
    if abs((time.time() if at is None else at) - int(stamp)) > TOLERANCE:
        return False
    expected = hmac.new(secret.encode(), stamp.encode() + b"." + payload, hashlib.sha256).hexdigest().encode()
    return any(hmac.compare_digest(expected, value.encode()) for key, value in pairs if key == "v1")


def _text(value) -> str | None:
    if isinstance(value, dict):
        value = value.get("id")
    return value if isinstance(value, str) and 0 < len(value) <= 64 else None


def apply(org: Organisation, kind: str, item: dict, created: int) -> bool:
    customer = _text(item.get("customer"))
    if item.get("customer") and customer is None:
        return False
    if kind.startswith("checkout.session."):
        if item.get("mode") != "subscription" or item.get("payment_status") not in ("paid", "no_payment_required"):
            return False
        subscription = _text(item.get("subscription"))
        status: str | None = "active"
    else:
        subscription = _text(item.get("id"))
        status = "canceled" if kind == "customer.subscription.deleted" else _text(item.get("status"))
    if not subscription or not status:
        return False
    current = subscription == org.stripe_subscription_id
    if not current and org.stripe_subscription_id and org.subscription_status not in ENDED:
        return False
    if created < (org.billing_event_at or 0):
        return False
    if current and org.subscription_status in ENDED and status not in ENDED:
        return False
    org.stripe_subscription_id = subscription
    org.stripe_customer_id = customer or org.stripe_customer_id
    org.subscription_status = status[:24]
    org.billing_event_at = created
    return True


async def check() -> tuple[bool, str]:
    missing = [name for name, value in (("STRIPE_SECRET_KEY", settings.stripe_secret_key),
                                        ("STRIPE_PRICE_ID", settings.stripe_price_id),
                                        ("STRIPE_WEBHOOK_SECRET", settings.stripe_webhook_secret)) if not value]
    if missing:
        return False, f"Set {', '.join(missing)} in backend/.env"
    try:
        async with httpx.AsyncClient(base_url=API, timeout=20) as client:
            response = await client.get(f"/v1/prices/{quote(settings.stripe_price_id, safe='')}", headers=_headers())
        response.raise_for_status()
        price = response.json()
    except (httpx.HTTPError, ValueError) as e:
        return False, f"Stripe refused to read the price ({type(e).__name__}). Check the key and price id."
    if not price.get("active") or not price.get("recurring"):
        return False, "The price must be active and recurring (a subscription price)."
    mode = "live" if price.get("livemode") else "test"
    return True, (f"Stripe can read the {mode}-mode price. No checkout or charge was made, and the webhook secret "
                  "is only proven when Stripe delivers an event.")
