"""User and officer administration endpoints with RBAC and jurisdiction scoping."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.core.rbac import Permission, UserRole, can_manage_target_role
from app.db.models.user import RefreshToken, User, UserSession
from app.db.session import get_db
from app.schemas.auth import OfficerCreateRequest, UserOut, UserUpdateAdminRequest
from app.services.audit_service import record_audit_event
from app.services.auth_service import create_official_user
from app.services.gis_service import get_descendant_jurisdiction_ids

router = APIRouter(prefix="/users", tags=["Users & Officers"])


@router.get("", response_model=list[UserOut])
def list_users(
    role: UserRole | None = None,
    department_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.USER_READ_SCOPED)),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    q = select(User).order_by(User.created_at.desc())
    if role is not None:
        q = q.where(User.role == role.value)
    if department_id is not None:
        q = q.where(User.department_id == department_id)

    if current_user.role == UserRole.DEPARTMENT_HEAD.value:
        if not current_user.department_id:
            return []
        q = q.where(User.department_id == current_user.department_id)
    elif current_user.role != UserRole.SUPER_ADMIN.value:
        if (
            current_user.role == UserRole.DISTRICT_COLLECTOR.value
            and not current_user.jurisdiction_id
        ):
            return []
        if current_user.jurisdiction_id:
            allowed_jurs = get_descendant_jurisdiction_ids(db, current_user.jurisdiction_id)
            q = q.where(User.jurisdiction_id.in_(allowed_jurs))

    users = db.execute(q).scalars().all()
    return [UserOut.model_validate(u) for u in users]


@router.get("/assignable", response_model=list[UserOut])
def list_assignable_staff(
    role: UserRole | None = None,
    department_id: uuid.UUID | None = None,
    jurisdiction_id: uuid.UUID | None = None,
    current_user: User = Depends(require_permission(Permission.COMPLAINT_ASSIGN)),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    """List active government staff eligible for role-based grievance assignment."""
    q = (
        select(User)
        .where(
            User.is_active.is_(True),
            User.role.notin_([UserRole.CITIZEN.value, UserRole.AUDITOR.value]),
        )
        .order_by(User.role.asc(), User.full_name.asc())
    )
    if role is not None:
        if role in {UserRole.CITIZEN, UserRole.AUDITOR}:
            return []
        q = q.where(User.role == role.value)
    if department_id is not None:
        q = q.where(User.department_id == department_id)
    if jurisdiction_id is not None:
        sub_jurs = get_descendant_jurisdiction_ids(db, jurisdiction_id)
        if not sub_jurs:
            return []
        q = q.where(User.jurisdiction_id.in_(sub_jurs))

    if current_user.role == UserRole.DEPARTMENT_HEAD.value:
        if not current_user.department_id:
            return []
        q = q.where(User.department_id == current_user.department_id)
    elif current_user.role in {
        UserRole.DISTRICT_COLLECTOR.value,
        UserRole.SECRETARIAT_OFFICER.value,
    }:
        if not current_user.jurisdiction_id:
            return []
        allowed_jurs = get_descendant_jurisdiction_ids(db, current_user.jurisdiction_id)
        q = q.where(User.jurisdiction_id.in_(allowed_jurs))

    staff = db.execute(q).scalars().all()
    return [UserOut.model_validate(u) for u in staff]


@router.post("/officials", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_official(
    request: Request,
    payload: OfficerCreateRequest,
    current_user: User = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> UserOut:
    user = create_official_user(db, payload, actor=current_user, ip_address=get_client_ip(request))
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut)
def update_user_admin(
    user_id: uuid.UUID,
    payload: UserUpdateAdminRequest,
    current_user: User = Depends(require_permission(Permission.USER_MANAGE)),
    db: Session = Depends(get_db),
) -> UserOut:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if not can_manage_target_role(current_user.role, target.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Government tier for {current_user.role} cannot modify user "
                f"with role {target.role}"
            ),
        )
    if payload.role is not None and not can_manage_target_role(current_user.role, payload.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Government tier for {current_user.role} cannot promote to role "
                f"{payload.role.value}"
            ),
        )

    if current_user.role != UserRole.SUPER_ADMIN.value:
        if (
            current_user.role == UserRole.DISTRICT_COLLECTOR.value
            and not current_user.jurisdiction_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="District Collector requires an assigned jurisdiction",
            )
        if current_user.jurisdiction_id:
            allowed_jurs = get_descendant_jurisdiction_ids(db, current_user.jurisdiction_id)
            if target.jurisdiction_id not in allowed_jurs:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot modify user outside your jurisdiction",
                )
            if payload.jurisdiction_id is not None and payload.jurisdiction_id not in allowed_jurs:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot move user outside your jurisdiction",
                )

    if payload.is_active is not None:
        target.is_active = payload.is_active
        if not payload.is_active:
            # Revoke sessions immediately when deactivating
            for s in db.execute(
                select(UserSession).where(UserSession.user_id == target.id)
            ).scalars():
                s.is_revoked = True
            for t in db.execute(
                select(RefreshToken).where(RefreshToken.user_id == target.id)
            ).scalars():
                t.is_revoked = True
    if payload.role is not None:
        target.role = payload.role.value
    if payload.department_id is not None:
        target.department_id = payload.department_id
    if payload.jurisdiction_id is not None:
        target.jurisdiction_id = payload.jurisdiction_id
    if payload.designation is not None:
        target.designation = payload.designation

    record_audit_event(
        db,
        actor_id=current_user.id,
        actor_role=current_user.role,
        action="USER_UPDATED_BY_ADMIN",
        resource_type="user",
        resource_id=str(target.id),
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    db.refresh(target)
    return UserOut.model_validate(target)
