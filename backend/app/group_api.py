"""Owner-authenticated and capability-scoped shared cart routes."""
from typing import Annotated
import time

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.errors import fail
from backend.app.models import GroupCart, GroupItem, Profile
from backend.services import groups
from backend.services.transactions import invalidate_confirmations


class GroupQuantity(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(ge=0, le=20, strict=True)


def group_router(session, current_profile) -> APIRouter:
    router = APIRouter(prefix="/api/groups")

    @router.post("")
    def create(body: groups.GroupCreate, owner: Profile = Depends(current_profile), db: Session = Depends(session)):
        result = groups.create(db, owner, body)
        db.commit()
        return result

    @router.get("")
    def list_groups(owner: Profile = Depends(current_profile), db: Session = Depends(session)):
        rows = db.scalars(select(GroupCart).where(GroupCart.owner_id == owner.user_id,
                          GroupCart.completed.is_(False)).order_by(GroupCart.expires_at.desc()).limit(20))
        return [{"group_id": row.id, "expires_at": row.expires_at, "revoked": bool(row.revoked_at)} for row in rows]

    @router.get("/{group_id}/owner")
    def owner_view(group_id: str, owner: Profile = Depends(current_profile), db: Session = Depends(session)):
        group = groups.owner_group(db, owner, group_id)
        return groups.snapshot(db, group, owner)

    @router.post("/{group_id}/merge")
    def merge(group_id: str, owner: Profile = Depends(current_profile), db: Session = Depends(session)):
        group = groups.owner_group(db, owner, group_id)
        result = groups.merge(db, owner, group)
        db.commit()
        return result

    @router.post("/{group_id}/revoke")
    def revoke(group_id: str, owner: Profile = Depends(current_profile), db: Session = Depends(session)):
        group = groups.owner_group(db, owner, group_id)
        group.revoked_at = time.time()
        if group.merged_version is None:
            group.completed = True
        invalidate_confirmations(db, owner.user_id)
        db.commit()
        return {"revoked": True}

    @router.post("/{group_id}/remove/{dish_id}")
    def remove(group_id: str, dish_id: str, owner: Profile = Depends(current_profile), db: Session = Depends(session)):
        group = groups.owner_group(db, owner, group_id)
        db.execute(delete(GroupItem).where(GroupItem.group_id == group.id, GroupItem.dish_id == dish_id))
        groups.changed(db, group)
        db.commit()
        return {"removed": True}

    def guest_context(request: Request, db: Session, token: str | None):
        groups.limit_guest(db, request.client.host if request.client else "unknown")
        if not token or len(token) > 128:
            fail("GROUP_NOT_FOUND", "Shared link required.", "Open the invitation link.", 404)
        return groups.guest_group(db, token)

    @router.post("/guest/join")
    def join(body: groups.GuestProfile, request: Request,
             token: Annotated[str | None, Header(alias="X-Group-Token")] = None, db: Session = Depends(session)):
        group, _ = guest_context(request, db, token)
        result = groups.join(db, group, body)
        db.commit()
        return result

    @router.get("/guest/view")
    def view(request: Request, token: Annotated[str | None, Header(alias="X-Group-Token")] = None,
             participant: Annotated[str | None, Header(alias="X-Group-Participant")] = None,
             db: Session = Depends(session)):
        group, owner = guest_context(request, db, token)
        guest = groups.guest_identity(db, group, participant or "")
        return groups.snapshot(db, group, owner, guest)

    @router.put("/guest/profile")
    def profile(body: groups.GuestProfile, request: Request,
                token: Annotated[str | None, Header(alias="X-Group-Token")] = None,
                participant: Annotated[str | None, Header(alias="X-Group-Participant")] = None,
                db: Session = Depends(session)):
        group, _ = guest_context(request, db, token)
        guest = groups.guest_identity(db, group, participant or "")
        groups.update_guest(db, group, guest, body)
        db.commit()
        return {"updated": True}

    @router.put("/guest/items")
    def item(body: GroupQuantity, request: Request,
             token: Annotated[str | None, Header(alias="X-Group-Token")] = None,
             participant: Annotated[str | None, Header(alias="X-Group-Participant")] = None,
             db: Session = Depends(session)):
        group, owner = guest_context(request, db, token)
        guest = groups.guest_identity(db, group, participant or "")
        groups.change_item(db, group, owner, guest, body.dish_id, body.quantity)
        db.commit()
        return {"updated": True}

    return router
