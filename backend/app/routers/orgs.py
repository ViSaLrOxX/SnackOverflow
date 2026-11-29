from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .. import datalog
from ..config import settings
from ..db import Course, Organisation, OrgMember, User, get_db, new_id
from ..services import billing, courses, insights, throttle
from .common import get_lecturer
from .games import _lock
from .insights import _data, _in_course, _rooms

router = APIRouter(prefix="/api", tags=["organisations"])
FREE_SEATS = 3
PAID_SEATS = 100
MAX_MODULES = 100
MAX_EVENT = 262_144


class NewOrg(BaseModel):
    user_id: str
    name: str = Field(min_length=1, max_length=120)


class JoinOrg(BaseModel):
    user_id: str
    code: str = Field(min_length=4, max_length=20)


class UserRef(BaseModel):
    user_id: str


class SetRole(BaseModel):
    user_id: str
    role: Literal["admin", "lecturer"]


class Share(BaseModel):
    user_id: str
    shared: bool


def seats(org: Organisation) -> int:
    return PAID_SEATS if billing.paid(org) else FREE_SEATS


async def _membership(db: AsyncSession, user_id: str) -> OrgMember | None:
    return await db.scalar(select(OrgMember).where(OrgMember.user_id == user_id))


async def _require(db: AsyncSession, org_id: str, user_id: str | None,
                   admin: bool = False) -> tuple[User, Organisation, OrgMember]:
    user = await get_lecturer(db, user_id)
    member = await _membership(db, user.id)
    org = await db.get(Organisation, org_id)
    if org is None or member is None or member.org_id != org.id:
        raise HTTPException(404, "Organisation not found")
    if admin and member.role != "admin":
        raise HTTPException(403, "Only an organisation admin can do that")
    return user, org, member


async def _members(db: AsyncSession, org_id: str) -> list[tuple[OrgMember, str]]:
    rows = await db.execute(select(OrgMember, User.name).join(User, User.id == OrgMember.user_id)
                            .where(OrgMember.org_id == org_id).order_by(OrgMember.joined_at, OrgMember.id))
    return [(member, name) for member, name in rows.all()]


async def _view(db: AsyncSession, user: User) -> dict:
    out: dict[str, Any] = {"org": None, "billing_available": billing.configured(), "free_seats": FREE_SEATS,
           "paid_seats": PAID_SEATS, "modules": []}
    mine = await courses.owned(db, user.id)
    member = await _membership(db, user.id)
    org = await db.get(Organisation, member.org_id) if member else None
    out["modules"] = [{"id": c.id, "name": c.name, "shared": org is not None and c.org_id == org.id} for c in mine]
    if org is None or member is None:
        return out
    admin = member.role == "admin"
    out["org"] = {
        "id": org.id, "name": org.name, "role": member.role, "seats": seats(org),
        "plan": "institution" if billing.paid(org) else "free", "subscription_status": org.subscription_status,
        "invite_code": org.invite_code if admin else None,
        "can_upgrade": admin and not billing.paid(org) and not billing.unfinished(org),
        "can_manage_billing": admin and bool(org.stripe_customer_id),
        "members": [{"id": m.id, "name": name, "role": m.role, "you": m.user_id == user.id}
                    for m, name in await _members(db, org.id)],
    }
    return out


@router.get("/orgs")
async def my_organisation(user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    return await _view(db, await get_lecturer(db, user_id))


@router.post("/orgs")
async def create_organisation(body: NewOrg, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_lecturer(db, body.user_id)
    name = " ".join(body.name.split())
    if not name:
        raise HTTPException(422, "Name the organisation")
    async with _lock(f"org-user:{user.id}"):
        if await _membership(db, user.id):
            raise HTTPException(409, "You're already in an organisation")
        org = Organisation(id=new_id(), name=name, invite_code=courses.new_join_code())
        db.add(org)
        db.add(OrgMember(id=new_id(), org_id=org.id, user_id=user.id, role="admin"))
        await db.commit()
    return await _view(db, user)


@router.post("/orgs/join")
async def join_organisation(body: JoinOrg, request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    user = await get_lecturer(db, body.user_id)
    ip = request.client.host if request.client else "unknown"
    throttle.attempt((throttle.join_by_user, user.id), (throttle.join_by_ip, ip))
    code = courses.clean_code(body.code)
    found = await db.scalar(select(Organisation.id).where(Organisation.invite_code == code))
    if found is None:
        raise HTTPException(404, "No organisation has that code")
    throttle.join_by_user.refund(user.id)
    throttle.join_by_ip.refund(ip)
    async with _lock(f"org:{found}"), _lock(f"org-user:{user.id}"):
        if await _membership(db, user.id):
            raise HTTPException(409, "You're already in an organisation")
        org = await db.get(Organisation, found)
        if org is None:
            raise HTTPException(404, "No organisation has that code")
        count = await db.scalar(select(func.count()).select_from(OrgMember).where(OrgMember.org_id == org.id))
        if (count or 0) >= seats(org):
            raise HTTPException(409, f"All {seats(org)} seats are taken. An admin can upgrade or free a seat.")
        db.add(OrgMember(id=new_id(), org_id=org.id, user_id=user.id, role="lecturer"))
        await db.commit()
    return await _view(db, user)


@router.post("/orgs/{org_id}/invite-code")
async def new_invite_code(org_id: str, body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    user, org, _ = await _require(db, org_id, body.user_id, admin=True)
    org.invite_code = courses.new_join_code()
    await db.commit()
    return await _view(db, user)


@router.put("/orgs/{org_id}/members/{member_id}")
async def set_role(org_id: str, member_id: str, body: SetRole, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(f"org:{org_id}"):
        user, org, _ = await _require(db, org_id, body.user_id, admin=True)
        members = [m for m, _ in await _members(db, org.id)]
        target = next((m for m in members if m.id == member_id), None)
        if target is None:
            raise HTTPException(404, "Member not found")
        if target.role == "admin" and body.role != "admin" and sum(m.role == "admin" for m in members) == 1:
            raise HTTPException(409, "Make someone else an admin first")
        target.role = body.role
        await db.commit()
    return await _view(db, user)


@router.delete("/orgs/{org_id}/members/{member_id}")
async def remove_member(org_id: str, member_id: str, user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(f"org:{org_id}"):
        user, org, mine = await _require(db, org_id, user_id)
        if member_id != mine.id and mine.role != "admin":
            raise HTTPException(403, "Only an organisation admin can do that")
        members = [m for m, _ in await _members(db, org.id)]
        target = next((m for m in members if m.id == member_id), None)
        if target is None:
            raise HTTPException(404, "Member not found")
        last = len(members) == 1
        if last and billing.unfinished(org):
            raise HTTPException(409, "Cancel the subscription under Manage billing before the last member leaves")
        if not last and target.role == "admin" and sum(m.role == "admin" for m in members) == 1:
            raise HTTPException(409, "Make someone else an admin first")
        await db.execute(update(Course).where(Course.org_id == org.id, Course.owner_id == target.user_id)
                         .values(org_id=None))
        await db.delete(target)
        if last:
            await db.delete(org)
        await db.commit()
    return await _view(db, user)


@router.put("/orgs/{org_id}/modules/{module_id}")
async def share_module(org_id: str, module_id: str, body: Share, db: AsyncSession = Depends(get_db)) -> dict:
    async with _lock(f"org:{org_id}"):
        user, org, _ = await _require(db, org_id, body.user_id)
        course = await db.get(Course, module_id)
        if course is None or course.owner_id != user.id:
            raise HTTPException(404, "Module not found")
        if body.shared and course.org_id != org.id:
            count = await db.scalar(select(func.count()).select_from(Course).where(Course.org_id == org.id))
            if (count or 0) >= MAX_MODULES:
                raise HTTPException(409, f"At most {MAX_MODULES} shared modules")
        course.org_id = org.id if body.shared else None
        await db.commit()
    return await _view(db, user)


@router.get("/orgs/{org_id}/insights")
async def organisation_insights(org_id: str, user_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    _, org, _ = await _require(db, org_id, user_id)
    lecturers = {m.user_id: name for m, name in await _members(db, org.id)}
    shared = [c for c in await db.scalars(select(Course).where(Course.org_id == org.id).order_by(Course.name))
              if c.owner_id in lecturers]
    rows, students, rooms, broken, repaired, mistakes = [], set(), set(), 0, 0, 0
    rooms_of: dict[str, list] = {}
    for course in shared:
        if course.owner_id not in rooms_of:
            rooms_of[course.owner_id] = await _rooms(db, course.owner_id)
        data = await _data(db, _in_course(rooms_of[course.owner_id], course.name), [course], False)
        summary = insights.summarise(data)
        enough = summary["enough"]
        repair = summary["repair"]
        rows.append({
            "id": course.id, "module": course.name, "lecturer": lecturers[course.owner_id], "enough": enough,
            "students": summary["students"] if enough else None, "rooms": summary["rooms"] if enough else None,
            "repair_rate": repair["rate"] if repair else None, "misconceptions": summary["misconceptions"],
            "concepts": [{"concept": c["concept"], "misunderstood": c["misunderstood"], "students": c["students"]}
                         for c in summary["concepts"][:3]],
            "confidently_wrong": next((
                {"topic": t["topic"], "percent": t["confidently_wrong"], "students": t["rated_students"]}
                for t in summary["topics"] if t["confidently_wrong"]), None),
        })
        if enough:
            students |= data.students
            rooms |= data.rooms
            mistakes += summary["misconceptions"]
            if repair:
                broken += repair["broken"]
                repaired += repair["repaired"]
    counted = sum(r["enough"] for r in rows)
    return {
        "min_students": settings.insights_min_students, "modules": rows,
        "totals": {"modules": counted, "students": len(students), "rooms": len(rooms), "misconceptions": mistakes,
                   "repair_rate": insights.percent(repaired, broken) if broken else None} if counted else None,
    }


@router.post("/orgs/{org_id}/billing/checkout")
async def start_checkout(org_id: str, body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    user, org, _ = await _require(db, org_id, body.user_id, admin=True)
    if not billing.configured():
        raise HTTPException(503, "Billing isn't set up on this server")
    if billing.paid(org) or billing.unfinished(org):
        raise HTTPException(409, "There's already a subscription. Use Manage billing.")
    try:
        with datalog.scope(f"user:{user.id}"):
            return {"url": await billing.checkout(org)}
    except billing.BillingError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/orgs/{org_id}/billing/portal")
async def open_portal(org_id: str, body: UserRef, db: AsyncSession = Depends(get_db)) -> dict:
    user, org, _ = await _require(db, org_id, body.user_id, admin=True)
    if not billing.configured():
        raise HTTPException(503, "Billing isn't set up on this server")
    if not org.stripe_customer_id:
        raise HTTPException(409, "There's nothing to manage yet")
    try:
        with datalog.scope(f"user:{user.id}"):
            return {"url": await billing.portal(org)}
    except billing.BillingError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/billing/webhook")
async def stripe_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    secret = settings.stripe_webhook_secret
    if not secret:
        raise HTTPException(503, "Billing isn't set up on this server")
    payload = bytearray()
    async for chunk in request.stream():
        payload += chunk
        if len(payload) > MAX_EVENT:
            raise HTTPException(413, "Event too large")
    if not billing.verify(bytes(payload), request.headers.get("stripe-signature", ""), secret):
        raise HTTPException(400, "Bad signature")
    try:
        event = json.loads(bytes(payload))
        kind, created, item = str(event["type"]), int(event["created"]), dict(event["data"]["object"])
        metadata = dict(item.get("metadata") or {})
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(400, "Unreadable event") from e
    if kind not in billing.EVENTS:
        return {"received": True, "applied": False}
    org_id = metadata.get("org_id") or item.get("client_reference_id")
    org = await db.get(Organisation, org_id) if isinstance(org_id, str) else None
    if org is None:
        return {"received": True, "applied": False}
    async with _lock(f"org:{org.id}"):
        await db.refresh(org)
        applied = billing.apply(org, kind, item, created)
        if applied:
            await db.commit()
    return {"received": True, "applied": applied}
