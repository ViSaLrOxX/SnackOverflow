import os
import tempfile

tmp = tempfile.mkdtemp(prefix="whisper-hardening-")
os.environ.update({"DATABASE_URL": f"sqlite+aiosqlite:///{tmp}/h.db", "STORAGE_DIR": f"{tmp}/storage",
                   "WHISPER_OFFLINE_ONLY": "", "TIGER_DATABASE_URL": "", "AUTH0_DOMAIN": "", "AUTH0_AUDIENCE": "",
                   "STRIPE_SECRET_KEY": "", "STRIPE_PRICE_ID": "", "STRIPE_WEBHOOK_SECRET": ""})
for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "GROQ_API_KEY"):
    os.environ[key] = ""

from fastapi.testclient import TestClient

from app.db import Organisation
from app.main import app
from app.services import billing, throttle

failures = []


def check(label, condition):
    if not condition:
        failures.append(label)
        print("FAIL", label)


def sub(sub_id, status="active", customer="cus_1"):
    return {"id": sub_id, "status": status, "customer": customer}


def fresh(**values):
    org = Organisation(id="o1", name="x", invite_code="ABCD2345", billing_event_at=0)
    for k, v in values.items():
        setattr(org, k, v)
    return org


org = fresh()
check("first subscription is accepted", billing.apply(org, "customer.subscription.updated", sub("sub_a"), 100))
check("a second live subscription does not replace the current one",
      not billing.apply(org, "customer.subscription.updated", sub("sub_b"), 200) and org.stripe_subscription_id == "sub_a")
check("a second subscription cannot cancel the current one",
      not billing.apply(org, "customer.subscription.deleted", sub("sub_b", "canceled"), 210)
      and org.subscription_status == "active")
check("older events are ignored", not billing.apply(org, "customer.subscription.updated", sub("sub_a", "past_due"), 50)
      and org.subscription_status == "active")
check("newer events are applied", billing.apply(org, "customer.subscription.updated", sub("sub_a", "past_due"), 300)
      and org.subscription_status == "past_due")
check("a late older cancel does not undo a newer state",
      not billing.apply(org, "customer.subscription.deleted", sub("sub_a", "canceled"), 250)
      and org.subscription_status == "past_due")
check("the current subscription can end", billing.apply(org, "customer.subscription.deleted", sub("sub_a"), 400)
      and org.subscription_status == "canceled")
check("an ended subscription cannot be revived by a late event",
      not billing.apply(org, "customer.subscription.updated", sub("sub_a", "active"), 350)
      and org.subscription_status == "canceled")
check("once ended, a new subscription is accepted",
      billing.apply(org, "customer.subscription.updated", sub("sub_c"), 500)
      and org.stripe_subscription_id == "sub_c" and org.subscription_status == "active")

long_id = "sub_" + "x" * 80
org = fresh()
check("a subscription id over 64 characters is refused, not truncated",
      not billing.apply(org, "customer.subscription.updated", sub(long_id), 10) and org.stripe_subscription_id is None)
check("a customer id over 64 characters is refused",
      not billing.apply(org, "customer.subscription.updated", sub("sub_a", customer="cus_" + "y" * 80), 10)
      and org.stripe_subscription_id is None)
check("an id of exactly 64 characters is kept",
      billing.apply(org, "customer.subscription.updated", sub("s" * 64), 10) and org.stripe_subscription_id == "s" * 64)

with TestClient(app) as c:
    def user(name, role):
        r = c.post("/api/users", json={"name": name, "role": role})
        return r.json()["id"]

    lecturer, other, pupil = user("Dr A", "educator"), user("Dr B", "educator"), user("Pat", "student")
    created = c.post("/api/orgs", json={"user_id": lecturer, "name": "Uni"})
    check("lecturer creates an organisation", created.status_code == 200)
    org_view = created.json()["org"]
    code, org_id = org_view["invite_code"], org_view["id"]

    check("student cannot create an organisation", c.post("/api/orgs", json={"user_id": pupil, "name": "Mine"}).status_code == 403)
    check("student cannot join with a valid code",
          c.post("/api/orgs/join", json={"user_id": pupil, "code": code}).status_code == 403)
    check("student cannot read organisation insights",
          c.get(f"/api/orgs/{org_id}/insights", params={"user_id": pupil}).status_code == 403)
    check("student cannot read the organisation view", c.get("/api/orgs", params={"user_id": pupil}).status_code == 403)
    check("student cannot open a module", c.post("/api/modules", json={"user_id": pupil, "name": "Phys"}).status_code == 403)
    check("student can still list and join modules", c.get("/api/modules", params={"user_id": pupil}).status_code == 200)
    made = c.post("/api/modules", json={"user_id": lecturer, "name": "Physics"})
    check("lecturer opens a module", made.status_code == 200)
    mod_code = made.json()["teaching"][0]["join_code"]
    check("student joins a module with its code", c.post("/api/modules/join", json={"user_id": pupil, "code": mod_code, "agree": True}).status_code == 200)
    mid = made.json()["teaching"][0]["id"]
    check("student cannot close a module", c.delete(f"/api/modules/{mid}", params={"user_id": pupil}).status_code == 403)
    throttle.module_by_user.reset()
    throttle.module_by_ip.reset()
    seen = [c.post("/api/modules/join", json={"user_id": pupil, "code": f"BAD{i}XXX", "agree": True}).status_code for i in range(7)]
    check("wrong module codes are throttled", seen[:5] == [404] * 5 and seen[5:] == [429, 429])
    throttle.module_by_user.reset()
    throttle.module_by_ip.reset()
    check("student cannot start checkout",
          c.post(f"/api/orgs/{org_id}/billing/checkout", json={"user_id": pupil}).status_code == 403)
    check("lecturer still reads insights", c.get(f"/api/orgs/{org_id}/insights", params={"user_id": lecturer}).status_code == 200)

    throttle.join_by_user.reset()
    throttle.join_by_ip.reset()
    codes = [c.post("/api/orgs/join", json={"user_id": other, "code": f"WRONG{i}XX"}).status_code for i in range(7)]
    check("wrong guesses are 404 then 429 for one user", codes[:5] == [404] * 5 and codes[5:] == [429, 429])
    blocked = c.post("/api/orgs/join", json={"user_id": other, "code": code})
    check("a blocked user cannot succeed with the right code either", blocked.status_code == 429
          and int(blocked.headers["retry-after"]) > 0)

    throttle.join_by_user.reset()
    throttle.join_by_ip.reset()
    ids = [user(f"Dr {i}", "educator") for i in range(25)]
    seen = [c.post("/api/orgs/join", json={"user_id": ids[i], "code": f"NOPE{i:02d}XX"}).status_code for i in range(25)]
    check("many users guessing from one address are throttled", seen[:20] == [404] * 20 and seen[20:] == [429] * 5)

    throttle.join_by_user.reset()
    throttle.join_by_ip.reset()
    good = c.post("/api/orgs/join", json={"user_id": other, "code": code})
    check("a right code joins", good.status_code == 200 and good.json()["org"]["role"] == "lecturer")

assert not failures, failures
print("HARDENING CHECKS PASSED")
