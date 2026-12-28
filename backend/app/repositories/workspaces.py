import hashlib
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.tables import Calibration, QualityRules, Workspace


def hash_key(key: str) -> str:
    """Only the hash is stored. A plain hash is enough for a random 122-bit key."""
    return hashlib.sha256(key.encode()).hexdigest()


def find_workspace_id(session: Session, key: str) -> UUID | None:
    return session.scalar(select(Workspace.id).where(Workspace.key_hash == hash_key(key)))


def ensure_workspace_id(session: Session, key: str) -> UUID:
    """Create the workspace on its first write."""
    key_hash = hash_key(key)
    session.execute(insert(Workspace).values(key_hash=key_hash).on_conflict_do_nothing())
    return session.scalars(select(Workspace.id).where(Workspace.key_hash == key_hash)).one()


def next_inspection_number(session: Session, workspace_id: UUID) -> int:
    """Increment the counter in the database, so concurrent requests never share a number."""
    return session.scalars(
        update(Workspace)
        .where(Workspace.id == workspace_id)
        .values(last_inspection_number=Workspace.last_inspection_number + 1)
        .returning(Workspace.last_inspection_number)
    ).one()


def get_quality_rules(session: Session, workspace_id: UUID | None) -> QualityRules | None:
    return session.get(QualityRules, workspace_id) if workspace_id else None


def get_calibration(session: Session, workspace_id: UUID | None) -> Calibration | None:
    return session.get(Calibration, workspace_id) if workspace_id else None
