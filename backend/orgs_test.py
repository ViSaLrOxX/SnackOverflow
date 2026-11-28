import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-orgs-")
os.environ.update({"DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/orgs.db", "STORAGE_DIR": f"{tmp}/storage",
                   "REQUIRE_CLOUD_CONSENT": "1", "WHISPER_OFFLINE_ONLY": "", "TIGER_DATABASE_URL": "",
                   "AUTH0_DOMAIN": "", "AUTH0_AUDIENCE": "", "INSIGHTS_MIN_STUDENTS": "3",
                   "STRIPE_SECRET_KEY": "", "STRIPE_PRICE_ID": "", "STRIPE_WEBHOOK_SECRET": "",
                   "WHISPER_BASE_URL": "https://app.example.test"})
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "YOUTUBE_API_KEY", "MISTRAL_API_KEY",
            "OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "COHERE_API_KEY", "ELEVENLABS_API_KEY", "GROQ_API_KEY"):
    os.environ[key] = ""

import asyncio
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qs

import httpx
from fastapi.testclient import TestClient

from app import check
from app.config import settings
from app.main import app

calls = []
stripe_up = [True]


def stripe(request):
    calls.append(request)
    if not stripe_up[0]:
        return httpx.Response(401, json={"error": {"message": "bad key sk_test_not_real"}})
    path = request.url.path
    if path == "/v1/checkout/sessions":
        return httpx.Response(200, json={"id": "cs_1", "url": "https://checkout.stripe.example/cs_1"})
    if path == "/v1/billing_portal/sessions":
        return httpx.Response(200, json={"url": "https://billing.stripe.example/p_1"})
    if path == "/v1/prices/price_test":
        return httpx.Response(200, json={"active": True, "recurring": {"interval": "month"}, "livemode": False})
    return httpx.Response(404)


real_init = httpx.AsyncClient.__init__


def fake_init(self, *args, **kwargs):
    kwargs["transport"] = httpx.MockTransport(stripe)
    real_init(self, *args, **kwargs)


httpx.AsyncClient.__init__ = fake_init


def configure(**values):
    for name, value in values.items():
        object.__setattr__(settings, name, value)


def expect(r, code=200):
    assert r.status_code == code, f"{r.request.method} {r.request.url.path}: {r.status_code} != {code}: {r.text}"
    return r.json()


SECRET = "whsec_test_only"

with TestClient(app) as c:
    def user(name):
        return expect(c.post("/api/users", json={"name": name, "role": "educator"}))["id"]

    lecturers = [user(f"Lecturer {i}") for i in range(5)]
    admin, second, third, fourth, outsider = lecturers
    students = [user(f"Student {i}") for i in range(4)]

    def mine(who):
        return expect(c.get("/api/orgs", params={"user_id": who}))

    start = mine(admin)
    assert start["org"] is None and not start["billing_available"] and start["modules"] == []
    made = expect(c.post("/api/orgs", json={"user_id": admin, "name": "  Glasgow   Engineering "}))["org"]
    assert made["name"] == "Glasgow Engineering" and made["role"] == "admin" and made["plan"] == "free"
    assert made["seats"] == 3 and len(made["invite_code"]) == 8 and made["can_upgrade"]
    org, code = made["id"], made["invite_code"]
    expect(c.post("/api/orgs", json={"user_id": admin, "name": "Another"}), 409)
    expect(c.post("/api/orgs/join", json={"user_id": second, "code": "ZZZZZZZZ"}), 404)
    joined = expect(c.post("/api/orgs/join", json={"user_id": second, "code": code.lower()}))["org"]
    assert joined["role"] == "lecturer" and joined["invite_code"] is None and not joined["can_upgrade"]
    expect(c.post("/api/orgs/join", json={"user_id": third, "code": code}))
    full = expect(c.post("/api/orgs/join", json={"user_id": fourth, "code": code}), 409)
    assert "seats are taken" in full["detail"]
    expect(c.get(f"/api/orgs/{org}/insights", params={"user_id": outsider}), 404)
    print("organisations: create, join by code, three free seats, outsiders see nothing")

    def member(who, of=admin):
        names = {u: f"Lecturer {i}" for i, u in enumerate(lecturers)}
        return next(m for m in mine(of)["org"]["members"] if m["name"] == names[who])["id"]

    expect(c.put(f"/api/orgs/{org}/members/{member(third)}", json={"user_id": second, "role": "admin"}), 403)
    expect(c.delete(f"/api/orgs/{org}/members/{member(third)}", params={"user_id": second}), 403)
    expect(c.post(f"/api/orgs/{org}/invite-code", json={"user_id": second}), 403)
    expect(c.put(f"/api/orgs/{org}/members/{member(admin)}", json={"user_id": admin, "role": "lecturer"}), 409)
    expect(c.delete(f"/api/orgs/{org}/members/{member(admin)}", params={"user_id": admin}), 409)

    def module(lecturer, name):
        made = expect(c.post("/api/modules", json={"user_id": lecturer, "name": name}))
        return next(m for m in made["teaching"] if m["name"] == name)

    def learn(student, mod, text, confidence=90):
        expect(c.post("/api/modules/join", json={"user_id": student, "code": mod["join_code"], "agree": True}))
        item = expect(c.post("/api/practice", json={"user_id": student, "mode": "check", "bank_id": "elec-resistor"}))
        expect(c.put(f"/api/practice/{item['id']}/confidence", json={"user_id": student, "confidence": confidence}))
        expect(c.post(f"/api/practice/{item['id']}/answer", json={"user_id": student, "text": text}))

    circuits, tiny, private = module(admin, "Circuits"), module(second, "Tiny"), module(second, "Private")
    for who in students[:3]:
        learn(who, circuits, "Because the resistor consumes current.")
    learn(students[3], tiny, "Because the resistor consumes current.")
    learn(students[0], private, "Because the resistor consumes current.")

    def totals(who=third):
        return expect(c.get(f"/api/orgs/{org}/insights", params={"user_id": who}))

    assert totals()["modules"] == [] and totals()["totals"] is None, "nothing is shared by default"
    expect(c.put(f"/api/orgs/{org}/modules/{circuits['id']}", json={"user_id": second, "shared": True}), 404)
    expect(c.put(f"/api/orgs/{org}/modules/{circuits['id']}", json={"user_id": outsider, "shared": True}), 404)
    expect(c.put(f"/api/orgs/{org}/modules/{circuits['id']}", json={"user_id": admin, "shared": True}))
    expect(c.put(f"/api/orgs/{org}/modules/{tiny['id']}", json={"user_id": second, "shared": True}))
    seen = totals()
    rows = {r["module"]: r for r in seen["modules"]}
    assert set(rows) == {"Circuits", "Tiny"}, rows
    assert rows["Circuits"]["enough"] and rows["Circuits"]["students"] == 3 and rows["Circuits"]["concepts"], rows
    assert rows["Circuits"]["confidently_wrong"]["percent"] == 100 and rows["Circuits"]["lecturer"] == "Lecturer 0"
    hidden = rows["Tiny"]
    assert not hidden["enough"] and hidden["students"] is None and hidden["rooms"] is None
    assert hidden["concepts"] == [] and hidden["misconceptions"] is None and hidden["confidently_wrong"] is None
    assert seen["totals"] == {"modules": 1, "students": 3, "rooms": 0, "misconceptions": 2, "repair_rate": None}, seen
    dumped = json.dumps(seen)
    assert not any(s in dumped for s in [*students, "Student ", "consumes current"]), "no student data"
    assert circuits["join_code"] not in dumped
    expect(c.delete(f"/api/orgs/{org}/members/{member(second)}", params={"user_id": admin}))
    assert [r["module"] for r in totals()["modules"]] == ["Circuits"], "a removed lecturer's modules leave with them"
    expect(c.get(f"/api/orgs/{org}/insights", params={"user_id": second}), 404)
    assert [m["name"] for m in mine(second)["modules"]] == ["Private", "Tiny"]
    print("shared modules: opt-in per module, small groups hidden from rows and totals, leaving unshares")

    old = code
    code = expect(c.post(f"/api/orgs/{org}/invite-code", json={"user_id": admin}))["org"]["invite_code"]
    assert code != old
    expect(c.post("/api/orgs/join", json={"user_id": second, "code": old}), 404)
    expect(c.post("/api/orgs/join", json={"user_id": second, "code": code}))

    unavailable = expect(c.post(f"/api/orgs/{org}/billing/checkout", json={"user_id": admin}), 503)
    assert "isn't set up" in unavailable["detail"] and calls == []
    expect(c.post("/api/billing/webhook", content=b"{}"), 503)
    configure(stripe_secret_key="sk_test_not_real", stripe_price_id="price_test", stripe_webhook_secret=SECRET)
    assert mine(admin)["billing_available"]
    expect(c.post(f"/api/orgs/{org}/billing/checkout", json={"user_id": second}), 403)
    expect(c.post(f"/api/orgs/{org}/billing/portal", json={"user_id": admin}), 409)
    configure(offline_only=True)
    expect(c.post(f"/api/orgs/{org}/billing/checkout", json={"user_id": admin}), 503)
    assert calls == [] and not asyncio.run(check.check("billing"))[0] and calls == []
    configure(offline_only=False)
    stripe_up[0] = False
    refused = expect(c.post(f"/api/orgs/{org}/billing/checkout", json={"user_id": admin}), 502)
    assert "sk_test" not in refused["detail"]
    stripe_up[0] = True
    url = expect(c.post(f"/api/orgs/{org}/billing/checkout", json={"user_id": admin}))["url"]
    assert url.startswith("https://checkout.stripe.example/")
    sent = calls[-1]
    form = {k: v[0] for k, v in parse_qs(sent.content.decode()).items()}
    assert str(sent.url) == "https://api.stripe.com/v1/checkout/sessions"
    assert sent.headers["authorization"] == "Bearer sk_test_not_real" and sent.headers["idempotency-key"]
    assert form == {"mode": "subscription", "line_items[0][price]": "price_test", "line_items[0][quantity]": "1",
                    "success_url": "https://app.example.test/#/org", "cancel_url": "https://app.example.test/#/org",
                    "client_reference_id": org, "metadata[org_id]": org, "subscription_data[metadata][org_id]": org}
    assert "Lecturer" not in sent.content.decode() and "Glasgow" not in sent.content.decode()
    expect(c.post(f"/api/orgs/{org}/billing/checkout", json={"user_id": admin}))
    assert calls[-1].headers["idempotency-key"] == sent.headers["idempotency-key"], "a double click reuses a checkout"
    log = expect(c.get("/api/egress", params={"user_id": admin}))["entries"]
    assert {e["service"] for e in log} == {"stripe"}
    assert mine(admin)["org"]["plan"] == "free", "starting a checkout changes nothing"
    print("checkout: admin only, sends only ids and the price, logged, off when unconfigured or offline")

    def send(kind, item, created, secret=SECRET, at=None, code=200, body=None):
        payload = body or json.dumps({"type": kind, "created": created, "data": {"object": item}}).encode()
        stamp = int(time.time()) if at is None else at
        signature = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
        return expect(c.post("/api/billing/webhook", content=payload,
                             headers={"Stripe-Signature": f"t={stamp},v1={signature}"}), code)

    done = {"mode": "subscription", "payment_status": "paid", "client_reference_id": org, "customer": "cus_1",
            "subscription": "sub_1", "metadata": {"org_id": org}}

    def sub(status, ident="sub_1"):
        return {"id": ident, "status": status, "customer": "cus_1", "metadata": {"org_id": org}}

    base = int(time.time())
    kind = "checkout.session.completed"
    send(kind, done, base, secret="whsec_wrong", code=400)
    send(kind, done, base, at=base - 3600, code=400)
    expect(c.post("/api/billing/webhook", content=b"{}", headers={"Stripe-Signature": "t=²,v1=é".encode()}), 400)
    expect(c.post("/api/billing/webhook", content=b"{}"), 400)
    send(kind, done, base, body=b"not json", code=400)
    send(kind, done, base, body=b"x" * 300_000, code=413)
    assert not send(kind, {**done, "payment_status": "unpaid"}, base)["applied"]
    assert not send(kind, {**done, "mode": "payment"}, base)["applied"]
    assert not send(kind, {**done, "client_reference_id": "nobody", "metadata": {}}, base)["applied"]
    assert not send("invoice.created", done, base)["applied"]
    assert mine(admin)["org"]["plan"] == "free"
    assert send(kind, done, base)["applied"]
    paid = mine(admin)["org"]
    assert paid["plan"] == "institution" and paid["seats"] == 100 and not paid["can_upgrade"]
    assert paid["can_manage_billing"] and not mine(third)["org"]["can_manage_billing"]
    assert "sub_1" not in json.dumps(paid) and "cus_1" not in json.dumps(paid)
    expect(c.post("/api/orgs/join", json={"user_id": fourth, "code": code}))
    expect(c.post(f"/api/orgs/{org}/billing/checkout", json={"user_id": admin}), 409)
    assert expect(c.post(f"/api/orgs/{org}/billing/portal", json={"user_id": admin}))["url"].endswith("p_1")
    assert parse_qs(calls[-1].content.decode())["customer"] == ["cus_1"]
    print("webhook: signed and fresh only; payment upgrades to 100 seats")

    update = "customer.subscription.updated"
    assert not send(update, sub("canceled"), base - 50)["applied"], "an older event changes nothing"
    assert not send(update, sub("canceled", "sub_old"), base + 1)["applied"], "another subscription ending is ignored"
    assert mine(admin)["org"]["plan"] == "institution"
    assert send(update, sub("past_due"), base + 10)["applied"]
    late = mine(admin)["org"]
    assert late["plan"] == "free" and late["seats"] == 3 and len(late["members"]) == 4
    assert not late["can_upgrade"] and late["can_manage_billing"], "an unpaid subscription is fixed in billing"
    assert send(update, sub("active"), base + 20)["applied"] and mine(admin)["org"]["plan"] == "institution"
    assert send("customer.subscription.deleted", sub("canceled"), base + 30)["applied"]
    ended = mine(admin)["org"]
    assert ended["plan"] == "free" and ended["can_upgrade"] and len(ended["members"]) == 4
    assert not send(update, sub("active"), base + 30)["applied"], "a cancelled subscription stays cancelled"
    expect(c.post("/api/orgs/join", json={"user_id": outsider, "code": code}), 409)
    assert send(update, sub("active", "sub_2"), base + 40)["applied"]
    assert mine(admin)["org"]["plan"] == "institution"
    print("subscriptions: stale or unrelated events ignored, downgrades keep members and block new joins")

    for who in (second, third, fourth):
        expect(c.delete(f"/api/orgs/{org}/members/{member(who)}", params={"user_id": admin}))
    blocked = expect(c.delete(f"/api/orgs/{org}/members/{member(admin)}", params={"user_id": admin}), 409)
    assert "Cancel the subscription" in blocked["detail"]
    send("customer.subscription.deleted", sub("canceled", "sub_2"), base + 50)
    gone = expect(c.delete(f"/api/orgs/{org}/members/{member(admin)}", params={"user_id": admin}))
    assert gone["org"] is None and gone["modules"][0]["shared"] is False
    expect(c.post("/api/orgs/join", json={"user_id": second, "code": code}), 404)
    print("closing: the last member can't leave a paying organisation; leaving deletes it and unshares modules")

    ok, detail = asyncio.run(check.check("billing"))
    assert ok and "test-mode" in detail and "No checkout or charge" in detail, detail
    stripe_up[0] = False
    ok, detail = asyncio.run(check.check("billing"))
    assert not ok and "sk_test" not in detail, detail
    assert calls[-1].method == "GET"
    stripe_up[0] = True
    configure(stripe_price_id="")
    ok, detail = asyncio.run(check.check("billing"))
    assert not ok and "STRIPE_PRICE_ID" in detail
    configure(stripe_price_id="price_test", auth0_domain="tenant.example.test", auth0_audience="api")
    expect(c.get("/api/orgs", params={"user_id": admin}), 401)
    assert send(kind, {**done, "client_reference_id": "nobody", "metadata": {}}, base) == {
        "received": True, "applied": False}, "Stripe reaches the webhook without signing in"
    send(kind, done, base, secret="whsec_wrong", code=400)
    print("billing check reads the price only; with sign-in on, only the signed webhook is public")

print("ALL ORGANISATION CHECKS PASSED")
