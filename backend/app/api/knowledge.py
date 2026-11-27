"""
Knowledge Vault API — create, list, get-by-id, and delete for KnowledgeEntry rows.

No auth system exists yet: follows the same single-default-user pattern
as projects.py.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, SQLModel, select

from app.db.models import KnowledgeEntry, User
from app.db.session import get_session

router = APIRouter(prefix="/api")

logger = logging.getLogger(__name__)


class KnowledgeEntryCreate(SQLModel):
    project_id: Optional[int] = None
    source_conversation_id: Optional[int] = None
    source_message_id: Optional[int] = None
    entry_type: str
    title: str
    summary: str
    content: Optional[Dict] = None
    tags: Optional[List[str]] = None


class KnowledgeEntryRead(SQLModel):
    id: int
    user_id: int
    project_id: Optional[int]
    source_conversation_id: Optional[int]
    source_message_id: Optional[int]
    entry_type: str
    title: str
    summary: str
    content: Optional[Dict]
    tags: Optional[List[str]]
    created_at: datetime
    updated_at: datetime


def _get_default_user(session: Session) -> User:
    """Mirrors projects.py's _get_default_user exactly — same lookup,
    same error, no duplicated divergent logic."""
    user = session.exec(select(User)).first()
    if user is None:
        raise HTTPException(
            status_code=500,
            detail=(
                "No user found. Run `python -m app.db.seed` from backend/ "
                "to create the default user before using this endpoint."
            ),
        )
    return user


@router.post("/knowledge", response_model=KnowledgeEntryRead, status_code=201)
def create_knowledge_entry(
    payload: KnowledgeEntryCreate, session: Session = Depends(get_session)
) -> KnowledgeEntry:
    user = _get_default_user(session)
    entry = KnowledgeEntry(user_id=user.id, **payload.dict())
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


@router.get("/knowledge", response_model=List[KnowledgeEntryRead])
def list_knowledge_entries(
    entry_type: Optional[str] = None,
    project_id: Optional[int] = None,
    session: Session = Depends(get_session),
) -> List[KnowledgeEntry]:
    user = _get_default_user(session)
    query = select(KnowledgeEntry).where(KnowledgeEntry.user_id == user.id)
    if entry_type is not None:
        query = query.where(KnowledgeEntry.entry_type == entry_type)
    if project_id is not None:
        query = query.where(KnowledgeEntry.project_id == project_id)
    return session.exec(query).all()


@router.get("/knowledge/{entry_id}", response_model=KnowledgeEntryRead)
def get_knowledge_entry(
    entry_id: int, session: Session = Depends(get_session)
) -> KnowledgeEntry:
    entry = session.get(KnowledgeEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Knowledge entry not found")
    return entry


@router.delete("/knowledge/{entry_id}", status_code=204, response_class=Response)
def delete_knowledge_entry(
    entry_id: int, session: Session = Depends(get_session)
) -> Response:
    """
    Hard delete of one Vault entry (Sprint 10, Y5). User-scoped, unlike
    get_knowledge_entry above: an entry that is missing or owned by another
    user returns the same 404, so the API does not reveal which ids exist
    for other users. No body on success. The log line is the only trace of
    a delete (there is no change history); it is written after the commit
    succeeds, from values captured before the delete.
    """
    user = _get_default_user(session)
    entry = session.get(KnowledgeEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        raise HTTPException(status_code=404, detail="Knowledge entry not found")
    deleted_id = entry.id
    deleted_type = entry.entry_type
    deleted_title = entry.title
    session.delete(entry)
    session.commit()
    logger.warning(
        "Vault entry deleted: id=%s entry_type=%s title=%r",
        deleted_id,
        deleted_type,
        deleted_title,
    )
    return Response(status_code=204)
