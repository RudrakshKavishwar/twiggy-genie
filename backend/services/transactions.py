from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from backend.app.models import Confirmation, Profile


def lock_profile(db: Session, profile: Profile) -> None:
    # A write acquires a row lock in PostgreSQL and a writer lock in SQLite.
    # Refresh after acquiring it so concurrent profile edits are visible.
    db.execute(update(Profile).where(Profile.user_id == profile.user_id)
               .values(budget=Profile.budget), execution_options={"synchronize_session": False})
    db.refresh(profile)


def invalidate_confirmations(db: Session, user_id: str) -> None:
    db.execute(delete(Confirmation).where(Confirmation.user_id == user_id,
                                         Confirmation.consumed_at.is_(None)))
