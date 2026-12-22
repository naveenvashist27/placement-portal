from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_password_hash
from app.dependencies.auth import RequireTpo
from app.models.audit import AuditLog
from app.models.enums import UserRole, UserStatus
from app.models.user import ApprovalRequest, PcellProfile, User
from app.routes.profile import serve_user_photo
from app.schemas.common import PaginatedResponse
from app.services.audit_service import write_audit

router = APIRouter(prefix="/api/tpo", tags=["tpo"])


class PcellMemberOut(BaseModel):
    id: int
    email: str
    full_name: str
    status: UserStatus
    enrollment_number: str | None = None
    course: str | None = None
    branch: str | None = None
    year_semester: str | None = None
    phone: str | None = None
    avatar_url: str | None = None
    has_profile_photo: bool = False
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class PcellMemberCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


@router.post("/pcell-members", response_model=PcellMemberOut, status_code=201)
async def create_pcell_member(body: PcellMemberCreate, db: AsyncSession = Depends(get_db), actor: User = RequireTpo):
    """The TPO creates a PCELL account directly. It is active at once; the member signs in with email + password."""
    email = body.email.lower()
    if (await db.execute(select(User).where(User.email == email))).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        hashed_password=get_password_hash(body.password),
        role=UserRole.PCELL_MEMBER,
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    await db.flush()
    await write_audit(db, actor, "CREATE_PCELL_MEMBER", "user", user.id)
    return user


@router.get("/pcell-members", response_model=PaginatedResponse[PcellMemberOut])
async def list_pcell_members(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = RequireTpo,
):
    stmt = (
        select(User, PcellProfile)
        .outerjoin(PcellProfile, PcellProfile.user_id == User.id)
        .where(User.role == UserRole.PCELL_MEMBER)
    )
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    result = await db.execute(stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    items = [
        PcellMemberOut(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            status=u.status,
            enrollment_number=p.enrollment_number if p else None,
            course=p.course if p else None,
            branch=p.branch if p else None,
            year_semester=p.year_semester if p else None,
            phone=p.phone if p else None,
            avatar_url=u.avatar_url,
            has_profile_photo=bool(u.profile_image_path),
            created_at=u.created_at,
        )
        for u, p in result.all()
    ]
    return PaginatedResponse(items=items, total=total or 0, page=page, page_size=page_size)


@router.get("/pcell-members/{user_id}/photo")
async def pcell_member_photo(user_id: int, db: AsyncSession = Depends(get_db), _: User = RequireTpo):
    user = await db.get(User, user_id)
    if not user or user.role != UserRole.PCELL_MEMBER:
        raise HTTPException(status_code=404, detail="PCELL member not found")
    return serve_user_photo(user)


@router.post("/pcell-members/{user_id}/approve")
async def approve_pcell(user_id: int, db: AsyncSession = Depends(get_db), actor: User = RequireTpo):
    user = await db.get(User, user_id)
    if not user or user.role != UserRole.PCELL_MEMBER:
        raise HTTPException(status_code=404, detail="PCELL member not found")
    user.status = UserStatus.ACTIVE
    req = await db.execute(select(ApprovalRequest).where(ApprovalRequest.user_id == user_id))
    for r in req.scalars():
        r.status = UserStatus.ACTIVE
        r.reviewed_by_id = actor.id
    await write_audit(db, actor, "APPROVE_PCELL_MEMBER", "user", user.id)
    return {"message": "Approved"}


@router.post("/pcell-members/{user_id}/reject")
async def reject_pcell(user_id: int, db: AsyncSession = Depends(get_db), actor: User = RequireTpo):
    user = await db.get(User, user_id)
    if not user or user.role != UserRole.PCELL_MEMBER:
        raise HTTPException(status_code=404, detail="PCELL member not found")
    user.status = UserStatus.REJECTED
    req = await db.execute(select(ApprovalRequest).where(ApprovalRequest.user_id == user_id))
    for r in req.scalars():
        r.status = UserStatus.REJECTED
        r.reviewed_by_id = actor.id
    await write_audit(db, actor, "REJECT_PCELL_MEMBER", "user", user.id)
    return {"message": "Rejected"}


@router.post("/pcell-members/{user_id}/suspend")
async def suspend_pcell(user_id: int, db: AsyncSession = Depends(get_db), actor: User = RequireTpo):
    user = await db.get(User, user_id)
    if not user or user.role != UserRole.PCELL_MEMBER:
        raise HTTPException(status_code=404, detail="PCELL member not found")
    user.status = UserStatus.SUSPENDED
    await write_audit(db, actor, "SUSPEND_PCELL_MEMBER", "user", user.id)
    return {"message": "Suspended"}


@router.post("/pcell-members/{user_id}/reactivate")
async def reactivate_pcell(user_id: int, db: AsyncSession = Depends(get_db), actor: User = RequireTpo):
    user = await db.get(User, user_id)
    if not user or user.role != UserRole.PCELL_MEMBER:
        raise HTTPException(status_code=404, detail="PCELL member not found")
    user.status = UserStatus.ACTIVE
    await write_audit(db, actor, "REACTIVATE_PCELL_MEMBER", "user", user.id)
    return {"message": "Reactivated"}


@router.get("/audit-logs")
async def audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = RequireTpo,
):
    stmt = select(AuditLog)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery()))
    result = await db.execute(stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    logs = [
        {
            "id": log.id,
            "actor_id": log.actor_id,
            "actor_role": log.actor_role.value,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": log.entity_id,
            "details": log.details,
            "created_at": log.created_at,
        }
        for log in result.scalars().all()
    ]
    return PaginatedResponse(items=logs, total=total or 0, page=page, page_size=page_size)
