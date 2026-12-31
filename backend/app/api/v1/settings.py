from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_csrf
from app.core.database import get_db
from app.models.user import User, UserSession
from app.schemas.auth import OwnerSettingsResponse, OwnerSettingsUpdate
from app.services.audit import record_audit_event
from app.services.auth import get_or_create_owner_settings

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=OwnerSettingsResponse)
def read_settings(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OwnerSettingsResponse:
    settings_row = get_or_create_owner_settings(db, user.id)
    return OwnerSettingsResponse.model_validate(settings_row)


@router.patch("", response_model=OwnerSettingsResponse)
def update_settings(
    payload: OwnerSettingsUpdate,
    request: Request,
    _session: UserSession = Depends(require_csrf),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OwnerSettingsResponse:
    settings_row = get_or_create_owner_settings(db, user.id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(settings_row, field, value)
    db.commit()
    db.refresh(settings_row)

    record_audit_event(
        db,
        action="settings.updated",
        owner_id=user.id,
        resource_type="owner_settings",
        resource_id=str(user.id),
        ip_address=get_client_ip(request),
        details={"updated_fields": sorted(changes.keys())},
    )
    return OwnerSettingsResponse.model_validate(settings_row)
