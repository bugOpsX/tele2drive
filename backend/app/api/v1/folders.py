import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_csrf
from app.core.database import get_db
from app.core.security import utcnow
from app.models.storage import Folder
from app.models.user import User, UserSession
from app.schemas.auth import MessageResponse
from app.schemas.drive import FolderCreateRequest, FolderResponse, FolderUpdateRequest
from app.services.audit import record_audit_event
from app.services.uploads import UploadValidationError, sanitize_filename

router = APIRouter(prefix="/folders", tags=["folders"])


def _build_path(db: Session, owner_id: uuid.UUID, name: str, parent_id: uuid.UUID | None) -> str:
    if parent_id is None:
        return f"/{name}"
    parent = db.scalar(
        select(Folder).where(
            Folder.id == parent_id, Folder.owner_id == owner_id, Folder.deleted_at.is_(None)
        )
    )
    if parent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent folder not found.")
    return f"{parent.normalized_path.rstrip('/')}/{name}"


@router.get("", response_model=list[FolderResponse])
def list_folders(
    parent_id: uuid.UUID | None = Query(default=None),
    all_folders: bool = Query(default=False, alias="all"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FolderResponse]:
    stmt = select(Folder).where(Folder.owner_id == user.id, Folder.deleted_at.is_(None))
    if not all_folders:
        if parent_id is None:
            stmt = stmt.where(Folder.parent_id.is_(None))
        else:
            stmt = stmt.where(Folder.parent_id == parent_id)
    stmt = stmt.order_by(Folder.normalized_path.asc())
    return [FolderResponse.model_validate(f) for f in db.scalars(stmt).all()]


@router.post("", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(
    payload: FolderCreateRequest,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FolderResponse:
    try:
        safe_name = sanitize_filename(payload.name)
    except UploadValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    path = _build_path(db, user.id, safe_name, payload.parent_id)
    folder = Folder(
        owner_id=user.id,
        parent_id=payload.parent_id,
        name=safe_name,
        normalized_path=path,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    record_audit_event(
        db,
        action="folder.created",
        owner_id=user.id,
        resource_type="folder",
        resource_id=str(folder.id),
        ip_address=get_client_ip(request),
        details={"path": folder.normalized_path},
    )
    return FolderResponse.model_validate(folder)


@router.patch("/{folder_id}", response_model=FolderResponse)
def update_folder(
    folder_id: uuid.UUID,
    payload: FolderUpdateRequest,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FolderResponse:
    folder = db.scalar(
        select(Folder).where(
            Folder.id == folder_id, Folder.owner_id == user.id, Folder.deleted_at.is_(None)
        )
    )
    if folder is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found.")

    if payload.name is not None:
        try:
            folder.name = sanitize_filename(payload.name)
        except UploadValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if "parent_id" in payload.model_fields_set:
        if payload.parent_id == folder.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Folder cannot be its own parent.")
        folder.parent_id = payload.parent_id

    folder.normalized_path = _build_path(db, user.id, folder.name, folder.parent_id)
    db.commit()
    db.refresh(folder)
    return FolderResponse.model_validate(folder)


@router.delete("/{folder_id}", response_model=MessageResponse)
def delete_folder(
    folder_id: uuid.UUID,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    folder = db.scalar(
        select(Folder).where(
            Folder.id == folder_id, Folder.owner_id == user.id, Folder.deleted_at.is_(None)
        )
    )
    if folder is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found.")
    folder.deleted_at = utcnow()
    db.commit()
    return MessageResponse(message="Folder removed.")
