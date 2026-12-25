"""Shared carts. Guest capabilities never authenticate as a user."""
import hashlib
import secrets
import time
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.app.errors import fail
from backend.app.models import (ChatSession, Dish, GroupCart, GroupItem, GroupParticipant, Profile, RateLimit, Restaurant)
from backend.app.schemas import CartChange, Diet, normalize_allergens
from backend.policy import dish_block, eta_minutes, restaurant_block, require_safe_dish
from backend.services.transactions import invalidate_confirmations, lock_profile


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class GuestProfile(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    diet: Diet
    allergens: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("Name is required")
        return value.strip()

    @field_validator("allergens")
    @classmethod
    def normalize(cls, value):
        return normalize_allergens(value)


class GroupCreate(BaseModel):
    max_total: int | None = Field(default=None, gt=0)
    session_id: str | None = Field(default=None, max_length=64)


def limit_guest(db: Session, ip: str) -> None:
    now = time.time()
    window = int(now // 60)
    key = f"group:{window}:{digest(ip)}"
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    stmt = insert(RateLimit).values(key=key, count=1, expires_at=(window + 1) * 60)
    count = db.scalar(stmt.on_conflict_do_update(index_elements=["key"],
                      set_={"count": RateLimit.count + 1}).returning(RateLimit.count))
    db.commit()
    if count > 120:
        fail("RATE_LIMITED", "Too many group requests.", "Try again in a minute.", 429)


def owner_group(db: Session, owner: Profile, group_id: str) -> GroupCart:
    lock_profile(db, owner)
    group = db.scalar(select(GroupCart).where(GroupCart.id == group_id, GroupCart.owner_id == owner.user_id))
    if not group or group.completed:
        fail("GROUP_NOT_FOUND", "Group is unavailable.", "Create a new group.", 404)
    return group


def guest_group(db: Session, token: str) -> tuple[GroupCart, Profile]:
    group = db.scalar(select(GroupCart).where(GroupCart.token_hash == digest(token)))
    if not group:
        fail("GROUP_NOT_FOUND", "Group is unavailable.", "Check the shared link.", 404)
    owner = db.get(Profile, group.owner_id)
    lock_profile(db, owner)
    db.refresh(group)
    if group.completed or group.revoked_at or group.expires_at <= time.time():
        fail("GROUP_EXPIRED", "This shared link has expired or been revoked.", "Ask for a new link.", 410)
    if restaurant_block(owner, db.get(Restaurant, group.restaurant_id)):
        fail("GROUP_UNAVAILABLE", "Restaurant is unavailable for this group.", "Ask the owner to choose another.", 409)
    return group, owner


def participants(db: Session, group: GroupCart) -> list[GroupParticipant]:
    return list(db.scalars(select(GroupParticipant).where(GroupParticipant.group_id == group.id)))


def guest_identity(db: Session, group: GroupCart, token: str) -> GroupParticipant:
    participant = db.scalar(select(GroupParticipant).where(GroupParticipant.group_id == group.id,
                             GroupParticipant.token_hash == digest(token)))
    if participant is None:
        fail("GUEST_UNAUTHORIZED", "Join this group first.", "Use your group invitation.", 401)
    return participant


def blocked_reason(db: Session, group: GroupCart, owner: Profile, dish: Dish,
                   guests: list[GroupParticipant] | None = None) -> str | None:
    from backend.agent.constraints import Limits
    limits = Limits.model_validate(group.constraints)
    restaurant = db.get(Restaurant, group.restaurant_id)
    if dish.restaurant_id != group.restaurant_id:
        return "OTHER_RESTAURANT"
    reason = dish_block(owner, restaurant, dish, diet=limits.diet, exclude_allergens=limits.allergens)
    if reason:
        return reason
    if not limits.min_spice <= dish.spice_level <= limits.max_spice:
        return "SPICE_RESTRICTION"
    if limits.max_eta_minutes and eta_minutes(owner, restaurant, dish.prep_minutes) > limits.max_eta_minutes:
        return "ETA_EXCEEDED"
    for guest in participants(db, group) if guests is None else guests:
        reason = dish_block(owner, restaurant, dish, diet=guest.diet, exclude_allergens=guest.allergens)
        if reason:
            return reason
    return None


def changed(db: Session, group: GroupCart) -> None:
    group.version += 1
    invalidate_confirmations(db, group.owner_id)


def create(db: Session, owner: Profile, data: GroupCreate) -> dict:
    from backend.services import commerce
    from backend.agent.constraints import Limits, minimum
    lock_profile(db, owner)
    summary = commerce.view_cart(db, owner)
    if not summary.items or not summary.restaurant_id:
        fail("EMPTY_CART", "Add a dish before creating a group.", "Choose a restaurant first.")
    if current_group(db, owner.user_id, summary.restaurant_id):
        fail("GROUP_ACTIVE", "A group already exists for this cart.", "Manage the existing group.", 409)
    restaurant = db.get(Restaurant, summary.restaurant_id)
    for item in summary.items:
        require_safe_dish(owner, restaurant, db.get(Dish, item.dish_id))
    limits = Limits()
    if data.session_id:
        chat = db.scalar(select(ChatSession).where(ChatSession.id == data.session_id, ChatSession.user_id == owner.user_id))
        if not chat:
            fail("SESSION_NOT_FOUND", "Chat session is unavailable.", "Start a new chat.", 404)
        limits = Limits.model_validate(chat.state.get("memory", {}).get("limits", {}))
        if limits.unknown_allergy:
            fail("ALLERGY_UNVERIFIED", "Clarify your allergy before sharing.", "Return to Genie.")
    token = secrets.token_urlsafe(32)
    group = GroupCart(id=str(uuid4()), owner_id=owner.user_id, restaurant_id=summary.restaurant_id,
                      token_hash=digest(token), expires_at=time.time() + 7200, version=0,
                      cart_hash=commerce.cart_hash(summary), completed=False)
    group.max_total = minimum(data.max_total, limits.max_total)
    group.constraints = limits.model_dump(mode="json")
    db.add(group)
    db.flush()
    for item in summary.items:
        db.add(GroupItem(group_id=group.id, participant_id="owner", dish_id=item.dish_id, quantity=item.quantity))
    invalidate_confirmations(db, owner.user_id)
    return {"group_id": group.id, "token": token, "expires_at": group.expires_at}


def join(db: Session, group: GroupCart, data: GuestProfile) -> dict:
    if len(participants(db, group)) >= 20:
        fail("GROUP_FULL", "This group is full.", "Ask the owner to start another group.")
    token = secrets.token_urlsafe(32)
    guest = GroupParticipant(id=str(uuid4()), group_id=group.id, token_hash=digest(token),
                             name=data.name, diet=data.diet, allergens=data.allergens)
    db.add(guest)
    changed(db, group)
    return {"participant_token": token}


def update_guest(db: Session, group: GroupCart, guest: GroupParticipant, data: GuestProfile) -> None:
    guest.name, guest.diet, guest.allergens = data.name, data.diet, data.allergens
    changed(db, group)


def change_item(db: Session, group: GroupCart, owner: Profile, guest: GroupParticipant,
                dish_id: str, quantity: int) -> None:
    if not 0 <= quantity <= 20:
        fail("INVALID_QUANTITY", "Quantity must be 0–20.", "Choose a valid quantity.")
    key = (group.id, guest.id, dish_id)
    item = db.get(GroupItem, key)
    if quantity:
        dish = db.get(Dish, dish_id)
        if not dish or blocked_reason(db, group, owner, dish):
            fail("GROUP_RESTRICTION", "Dish is unavailable under group restrictions.", "Choose a safe dish.")
        total = db.scalar(select(func.sum(GroupItem.quantity)).where(
            GroupItem.group_id == group.id, GroupItem.dish_id == dish_id)) or 0
        if total - (item.quantity if item else 0) + quantity > 20:
            fail("INVALID_QUANTITY", "Group quantity exceeds 20.", "Reduce the quantity.")
        if item:
            item.quantity = quantity
        else:
            db.add(GroupItem(group_id=group.id, participant_id=guest.id, dish_id=dish_id, quantity=quantity))
    elif item:
        db.delete(item)
    changed(db, group)


def snapshot(db: Session, group: GroupCart, owner: Profile, guest: GroupParticipant | None = None) -> dict:
    from backend.services.catalog import dish_view
    restaurant = db.get(Restaurant, group.restaurant_id)
    names = {p.id: p.name for p in participants(db, group)}
    guests = participants(db, group)
    names["owner"] = "Host"
    rows = db.scalars(select(GroupItem).where(GroupItem.group_id == group.id)).all()
    items = []
    for row in rows:
        dish = db.get(Dish, row.dish_id)
        items.append({"item_id": row.participant_id + ":" + dish.id,
                      "dish_id": dish.id, "name": dish.name, "price": dish.price, "quantity": row.quantity,
                      "added_by": names.get(row.participant_id, "Guest"), "own": bool(guest and row.participant_id == guest.id),
                      "blocked_reason": blocked_reason(db, group, owner, dish, guests)})
    menu = []
    for dish in db.scalars(select(Dish).where(Dish.restaurant_id == group.restaurant_id).order_by(Dish.id)):
        reason = blocked_reason(db, group, owner, dish, guests)
        menu.append({"id": dish.id, "name": dish.name, "price": dish.price, "blocked_reason": reason})
    return {"restaurant_name": restaurant.name, "items": items, "menu": menu,
            "your_preferences": ({"name": guest.name, "diet": guest.diet, "allergens": guest.allergens}
                                 if guest else None),
            "total": sum(i["price"] * i["quantity"] for i in items), "max_total": group.max_total,
            "version": group.version, "merged": group.merged_version == group.version}


def active_merged(db: Session, owner_id: str, restaurant_id: str) -> GroupCart | None:
    return db.scalar(select(GroupCart).where(GroupCart.owner_id == owner_id,
        GroupCart.restaurant_id == restaurant_id, GroupCart.merged_version.is_not(None),
        GroupCart.completed.is_(False)))


def current_group(db: Session, owner_id: str, restaurant_id: str) -> GroupCart | None:
    from sqlalchemy import or_, and_
    return db.scalar(select(GroupCart).where(GroupCart.owner_id == owner_id,
        GroupCart.restaurant_id == restaurant_id, GroupCart.completed.is_(False),
        or_(GroupCart.merged_version.is_not(None),
            and_(GroupCart.revoked_at.is_(None), GroupCart.expires_at > time.time()))))


def validate_merged(db: Session, owner: Profile, restaurant_id: str, items: list[tuple[Dish, int]]) -> None:
    group = current_group(db, owner.user_id, restaurant_id)
    if not group:
        return
    if group.merged_version is None or group.merged_version != group.version:
        fail("GROUP_CHANGED", "The group changed after review.", "Review and merge the group again.", 409)
    if any(blocked_reason(db, group, owner, dish) for dish, _ in items):
        fail("GROUP_RESTRICTION", "A cart item conflicts with group restrictions.", "Review the group cart.")
    if group.max_total and sum(d.price * q for d, q in items) > group.max_total:
        fail("BUDGET_EXCEEDED", "Group total exceeds the requested maximum.", "Reduce the cart total.")


def merge(db: Session, owner: Profile, group: GroupCart) -> dict:
    from backend.services import commerce
    current_group_row = current_group(db, owner.user_id, group.restaurant_id)
    if not current_group_row or current_group_row.id != group.id:
        fail("GROUP_EXPIRED", "This group is no longer active.", "Create a new group.", 409)
    other = active_merged(db, owner.user_id, group.restaurant_id)
    if other and other.id != group.id:
        fail("GROUP_ACTIVE", "Another group is already merged.", "Finish that order first.", 409)
    current = commerce.view_cart(db, owner)
    if commerce.cart_hash(current) != group.cart_hash:
        fail("CART_CHANGED", "Your cart changed since the group was created.", "Create a new group.", 409)
    rows = db.scalars(select(GroupItem).where(GroupItem.group_id == group.id)).all()
    quantities = {}
    for row in rows:
        dish = db.get(Dish, row.dish_id)
        if blocked_reason(db, group, owner, dish):
            fail("GROUP_RESTRICTION", "Remove blocked items before merging.", "Review the group menu.")
        quantities[dish.id] = quantities.get(dish.id, 0) + row.quantity
    if not quantities or any(q > 20 for q in quantities.values()):
        fail("INVALID_QUANTITY", "Group cart is empty or exceeds quantity limits.", "Review the group.")
    total = sum(db.get(Dish, key).price * qty for key, qty in quantities.items())
    if group.max_total and total > group.max_total:
        fail("BUDGET_EXCEEDED", "Group total exceeds the requested maximum.", "Reduce the group total.")
    # Remove and rebuild only the selected restaurant cart, in the same transaction.
    for item in current.items:
        commerce.change_cart(db, owner, CartChange(dish_id=item.dish_id, quantity=0, mode="set"))
    for dish_id, qty in quantities.items():
        commerce.change_cart(db, owner, CartChange(dish_id=dish_id, quantity=qty, mode="set"))
    summary = commerce.view_cart(db, owner)
    group.cart_hash = commerce.cart_hash(summary)
    group.merged_version = group.version
    invalidate_confirmations(db, owner.user_id)
    return summary.model_dump(mode="json")
