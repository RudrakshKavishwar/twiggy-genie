import hashlib
import json
import os
import secrets
import time
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.errors import fail
from backend.app.models import Cart, CartItem, Confirmation, Dish, Order, OrderEvent, OrderItem, Profile, Restaurant
from backend.app.schemas import (AddressView, CartChange, CartItemView, CartView, EventView, OrderItemView,
                                 OrderStatus, OrderView, PlaceInput, PreviewInput, PreviewResponse)
from backend.policy import (HIGH_VALUE_THRESHOLD, check_cart, check_quantity, dish_block, eta_minutes,
                            require_safe_dish, total_price)
from backend.services.transactions import invalidate_confirmations, lock_profile

CONFIRMATION_SECONDS = 300
STAGES: tuple[OrderStatus, ...] = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")


def now() -> float:
    return time.time()


def get_cart(db: Session, profile: Profile) -> Cart | None:
    return db.scalar(select(Cart).where(Cart.user_id == profile.user_id))


def catalog_dish(db: Session, dish_id: str) -> Dish:
    dish = db.scalar(select(Dish).where(Dish.id == dish_id).with_for_update(read=True))
    if dish is None:
        fail("DISH_NOT_FOUND", "Dish does not exist.", "Search for its dish ID.", 404)
    return dish


def cart_contents(db: Session, profile: Profile, cart: Cart | None,
                  *, lock_catalog: bool = False, restaurant_id: str | None = None) -> tuple[Restaurant | None, list[tuple[Dish, int]]]:
    selected = restaurant_id or (cart.restaurant_id if cart else None)
    if cart is None or selected is None:
        return None, []
    restaurant_query = select(Restaurant).where(Restaurant.id == selected)
    items_query = (select(Dish, CartItem.quantity).join(CartItem, Dish.id == CartItem.dish_id)
                   .join(Cart, Cart.id == CartItem.cart_id)
                   .where(Cart.id == cart.id, Cart.user_id == profile.user_id,
                          Dish.restaurant_id == selected).order_by(Dish.id))
    if lock_catalog:
        restaurant_query = restaurant_query.with_for_update(read=True)
        items_query = items_query.with_for_update(read=True, of=Dish)
    restaurant = db.scalar(restaurant_query)
    if restaurant is None:
        fail("RESTAURANT_NOT_FOUND", "Restaurant no longer exists.", "Choose another restaurant.", 404)
    items = [(dish, quantity) for dish, quantity in db.execute(items_query)]
    return restaurant, items


def address(profile: Profile) -> AddressView:
    return AddressView(city=profile.city, lat=profile.lat, lng=profile.lng)


def summarize(profile: Profile, restaurant: Restaurant | None, items: list[tuple[Dish, int]]) -> CartView:
    total = total_price(items)
    views = []
    eta = None
    if restaurant and items:
        eta = eta_minutes(profile, restaurant, max(dish.prep_minutes for dish, _ in items))
        for dish, quantity in items:
            views.append(CartItemView(dish_id=dish.id, name=dish.name, price=dish.price,
                                      spice_level=dish.spice_level, quantity=quantity, subtotal=dish.price * quantity,
                                      blocked_reason=dish_block(profile, restaurant, dish)))
    return CartView(restaurant_id=restaurant.id if restaurant else None,
                    restaurant_name=restaurant.name if restaurant else None, items=views, total=total,
                    eta_minutes=round(eta, 2) if eta is not None else None, address=address(profile),
                    warning="Cart total exceeds your default budget." if total > profile.budget else None)


def view_cart(db: Session, profile: Profile) -> CartView:
    return summarize(profile, *cart_contents(db, profile, get_cart(db, profile)))


def list_carts(db: Session, profile: Profile) -> list[CartView]:
    cart = get_cart(db, profile)
    if cart is None:
        return []
    ids = db.scalars(select(Dish.restaurant_id).join(CartItem, Dish.id == CartItem.dish_id)
                     .where(CartItem.cart_id == cart.id).distinct()).all()
    ordered = ([cart.restaurant_id] if cart.restaurant_id in ids else []) + sorted(
        restaurant_id for restaurant_id in ids if restaurant_id != cart.restaurant_id)
    return [summarize(profile, *cart_contents(db, profile, cart, restaurant_id=restaurant_id))
            for restaurant_id in ordered]


def select_cart(db: Session, profile: Profile, restaurant_id: str) -> CartView:
    lock_profile(db, profile)
    cart = get_cart(db, profile)
    restaurant, items = cart_contents(db, profile, cart, restaurant_id=restaurant_id)
    if not items:
        fail("CART_NOT_FOUND", "No cart for that restaurant.", "Choose a restaurant with items.", 404)
    cart.restaurant_id = restaurant_id
    invalidate_confirmations(db, profile.user_id)
    return summarize(profile, restaurant, items)


def change_cart(db: Session, profile: Profile, change: CartChange) -> CartView:
    check_quantity(change.quantity, allow_zero=change.mode == "set")
    lock_profile(db, profile)
    cart = get_cart(db, profile)
    restaurant, items = cart_contents(db, profile, cart, lock_catalog=True)
    existing = {dish.id: (dish, quantity) for dish, quantity in items}

    # Removing items is always allowed, including after stricter profile changes.
    if change.quantity == 0:
        if cart and change.dish_id not in existing:
            other = db.get(CartItem, (cart.id, change.dish_id))
            if other:
                db.delete(other)
                invalidate_confirmations(db, profile.user_id)
                db.flush()
                return view_cart(db, profile)
        if change.dish_id not in existing:
            return summarize(profile, restaurant, items)
        db.delete(db.get(CartItem, (cart.id, change.dish_id)))
        del existing[change.dish_id]
        if not existing:
            db.flush()
            remaining = list_carts(db, profile)
            cart.restaurant_id = remaining[0].restaurant_id if remaining else None
            invalidate_confirmations(db, profile.user_id)
            return remaining[0] if remaining else summarize(profile, None, [])
        invalidate_confirmations(db, profile.user_id)
        return summarize(profile, restaurant, list(existing.values()))

    dish = catalog_dish(db, change.dish_id)
    target = db.scalar(select(Restaurant).where(Restaurant.id == dish.restaurant_id).with_for_update(read=True))
    if target is None:
        fail("RESTAURANT_NOT_FOUND", "Restaurant no longer exists.", "Choose another restaurant.", 404)
    require_safe_dish(profile, target, dish)

    switching = bool(cart and cart.restaurant_id != target.id)
    _, target_items = cart_contents(db, profile, cart, lock_catalog=True, restaurant_id=target.id)
    existing = {item.id: (item, quantity) for item, quantity in target_items}
    replacing = switching and change.replace_cart

    previous = existing.get(dish.id)
    quantity = change.quantity + previous[1] if previous and change.mode == "add" else change.quantity
    check_quantity(quantity)
    existing[dish.id] = (dish, quantity)
    check_cart(profile, target, list(existing.values()), PreviewInput())

    if cart is None:
        cart = Cart(id=str(uuid4()), user_id=profile.user_id, restaurant_id=target.id)
        db.add(cart)
        db.flush()
    if replacing:
        for old_dish, _ in items:
            db.delete(db.get(CartItem, (cart.id, old_dish.id)))
    cart.restaurant_id = target.id
    if previous is None:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
    else:
        db.get(CartItem, (cart.id, dish.id)).quantity = quantity
    if previous is None or previous[1] != quantity or switching:
        invalidate_confirmations(db, profile.user_id)
    return summarize(profile, target, list(existing.values()))


def cart_hash(summary: CartView) -> str:
    snapshot = {
        "restaurant_id": summary.restaurant_id,
        "address": summary.address.model_dump(),
        "total": summary.total,
        "items": sorted((item.dish_id, item.quantity, item.price) for item in summary.items),
    }
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validated_cart(db: Session, profile: Profile, constraints: PreviewInput) -> tuple[Cart, CartView]:
    cart = get_cart(db, profile)
    restaurant, items = cart_contents(db, profile, cart, lock_catalog=True)
    if cart is None or restaurant is None or not items:
        fail("EMPTY_CART", "Your cart is empty.", "Add a dish first.")
    check_cart(profile, restaurant, items, constraints)
    from backend.services.groups import validate_merged
    validate_merged(db, profile, restaurant.id, items)
    return cart, summarize(profile, restaurant, items)


def preview_order(db: Session, profile: Profile, constraints: PreviewInput) -> PreviewResponse:
    lock_profile(db, profile)
    _, summary = validated_cart(db, profile, constraints)
    confirmation = Confirmation(id=secrets.token_urlsafe(32), user_id=profile.user_id,
                                cart_hash=cart_hash(summary), expires_at=now() + CONFIRMATION_SECONDS,
                                consumed_at=None, constraints=constraints.model_dump())
    db.add(confirmation)
    return PreviewResponse(confirmation_id=confirmation.id, summary=summary, expires_at=confirmation.expires_at,
                           requires_high_value_confirmation=summary.total > HIGH_VALUE_THRESHOLD,
                           budget_warning=summary.warning)


def place_order(db: Session, profile: Profile, request: PlaceInput) -> OrderView:
    lock_profile(db, profile)
    confirmation = db.scalar(select(Confirmation).where(Confirmation.id == request.confirmation_id,
                                                         Confirmation.user_id == profile.user_id))
    if confirmation is None:
        fail("INVALID_CONFIRMATION", "Confirmation is unknown or invalidated.", "Preview the cart again.", 409)
    if confirmation.consumed_at is not None:
        fail("CONFIRMATION_USED", "Confirmation has already placed an order.", "View the original order.", 409)
    if confirmation.expires_at <= now():
        fail("CONFIRMATION_EXPIRED", "Confirmation has expired.", "Preview the cart again.", 409)
    cart, summary = validated_cart(db, profile, PreviewInput.model_validate(confirmation.constraints))
    if cart_hash(summary) != confirmation.cart_hash:
        fail("CART_CHANGED", "Cart or prices changed after preview.", "Preview the cart again.", 409)
    if summary.total > HIGH_VALUE_THRESHOLD and not request.high_value_confirmed:
        fail("HIGH_VALUE_CONFIRMATION_REQUIRED", "Order total exceeds Rs. 2000.",
             "Ask the user for a second explicit confirmation.", 409)

    timestamp = now()
    if confirmation.expires_at <= timestamp:
        fail("CONFIRMATION_EXPIRED", "Confirmation has expired.", "Preview the cart again.", 409)
    confirmation.consumed_at = timestamp
    from backend.services.groups import active_merged
    group = active_merged(db, profile.user_id, summary.restaurant_id)
    if group:
        group.completed = True
        group.revoked_at = timestamp
    order = Order(id=str(uuid4()), user_id=profile.user_id, restaurant_id=summary.restaurant_id,
                  confirmation_id=confirmation.id, total=summary.total, address=summary.address.model_dump(),
                  placed_at=timestamp, cancelled_at=None)
    db.add(order)
    db.flush()
    for item in summary.items:
        db.add(OrderItem(order_id=order.id, dish_id=item.dish_id, quantity=item.quantity, price=item.price))
        db.delete(db.get(CartItem, (cart.id, item.dish_id)))
    db.flush()
    remaining = list_carts(db, profile)
    cart.restaurant_id = remaining[0].restaurant_id if remaining else None
    db.add(OrderEvent(order_id=order.id, status="PLACED", timestamp=timestamp))
    invalidate_confirmations(db, profile.user_id)
    db.flush()
    return order_view(db, profile, order, timestamp)


def order_events(order: Order, timestamp: float) -> list[EventView]:
    step = float(os.getenv("SIM_STEP_SECONDS", "20"))
    if step <= 0:
        raise ValueError("SIM_STEP_SECONDS must be positive")
    until = order.cancelled_at if order.cancelled_at is not None else timestamp
    elapsed = max(0, until - order.placed_at)
    events = [EventView(status=status, timestamp=order.placed_at + index * step)
              for index, status in enumerate(STAGES) if index * step <= elapsed]
    if order.cancelled_at is not None:
        events.append(EventView(status="CANCELLED", timestamp=order.cancelled_at))
    return events


def order_view(db: Session, profile: Profile, order: Order, timestamp: float) -> OrderView:
    rows = db.execute(select(OrderItem, Dish.name).join(Dish, Dish.id == OrderItem.dish_id)
                      .join(Order, Order.id == OrderItem.order_id)
                      .where(Order.id == order.id, Order.user_id == profile.user_id).order_by(OrderItem.dish_id))
    items = [OrderItemView(dish_id=item.dish_id, name=name, price=item.price, quantity=item.quantity,
                           subtotal=item.price * item.quantity) for item, name in rows]
    events = order_events(order, timestamp)
    return OrderView(order_id=order.id, restaurant_id=order.restaurant_id, items=items, total=order.total,
                     address=AddressView.model_validate(order.address), status=events[-1].status,
                     placed_at=order.placed_at, cancelled_at=order.cancelled_at, events=events)


def get_order(db: Session, profile: Profile, order_id: str) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == profile.user_id))
    if order is None:
        fail("ORDER_NOT_FOUND", "Order does not exist.", "Check your order ID.", 404)
    return order


def track_order(db: Session, profile: Profile, order_id: str) -> OrderView:
    return order_view(db, profile, get_order(db, profile, order_id), now())


def list_orders(db: Session, profile: Profile, limit: int = 10) -> list[OrderView]:
    """Return the user's newest orders only; never expose another user's history."""
    orders = db.scalars(select(Order).where(Order.user_id == profile.user_id)
                        .order_by(Order.placed_at.desc(), Order.id.desc()).limit(min(limit, 10))).all()
    timestamp = now()
    return [order_view(db, profile, order, timestamp) for order in orders]


def cancel_order(db: Session, profile: Profile, order_id: str) -> OrderView:
    lock_profile(db, profile)
    order = get_order(db, profile, order_id)
    timestamp = now()
    status = order_events(order, timestamp)[-1].status
    if status == "CANCELLED":
        return order_view(db, profile, order, timestamp)
    if status not in ("PLACED", "ACCEPTED"):
        fail("CANCEL_NOT_ALLOWED", "Order has started preparation.", "Track the order for updates.", 409)
    order.cancelled_at = timestamp
    db.add(OrderEvent(order_id=order.id, status="CANCELLED", timestamp=timestamp))
    return order_view(db, profile, order, timestamp)
