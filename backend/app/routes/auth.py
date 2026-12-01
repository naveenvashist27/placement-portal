import base64
import binascii
import hashlib
import logging
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.google import verify_google_credential
from app.core.rate_limit import check_limit, rate_limit
from app.core.security import (
    create_access_token,
    create_password_reset_token,
    decode_token,
    get_password_hash,
    verify_password,
)
from app.dependencies.auth import get_current_user
from app.models.enums import UserRole, UserStatus
from app.models.user import ApprovalRequest, PasswordResetToken, PcellProfile, StudentProfile, User
from app.utils.storage import StorageService
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    GoogleLoginResponse,
    LoginRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserPublic,
)
from app.schemas.common import MessageResponse as Msg

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("login", limit=10, window_s=300))],
)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """Email + password sign-in. Used by the TPO and PCELL staff; students sign in with Google."""
    # Also cap attempts per account (across all IPs) so a distributed guesser can't hammer one email.
    check_limit(f"login-acct:{body.email.lower()}", limit=20, window_s=900)
    result = await db.execute(select(User).where(User.email == body.email.lower()))
    user = result.scalar_one_or_none()
    if not user or not user.hashed_password or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if user.status == UserStatus.PENDING:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is pending approval")
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active")
    token = create_access_token(str(user.id), {"role": user.role.value})
    return TokenResponse(access_token=token, role=user.role, full_name=user.full_name)


_PHOTO_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,(.+)$", re.DOTALL)


async def _save_profile_photo(data_url: str | None) -> str | None:
    if not data_url:
        return None
    match = _PHOTO_RE.match(data_url.strip())
    if not match:
        raise HTTPException(status_code=400, detail="Profile photo must be a PNG, JPEG, or WebP image")
    fmt, b64 = match.groups()
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid profile photo encoding") from exc
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Profile photo must be 2 MB or smaller")
    ext = "jpg" if fmt == "jpeg" else fmt
    mime = "image/jpeg" if fmt in ("jpeg", "jpg") else f"image/{fmt}"
    return await StorageService().upload("pcell_photos", f"avatar.{ext}", raw, mime)


@router.post(
    "/google",
    response_model=GoogleLoginResponse,
    dependencies=[Depends(rate_limit("google", limit=30, window_s=300))],
)
async def google_login(body: GoogleLoginRequest, db: AsyncSession = Depends(get_db)):
    """Sign in with Google as a Student or PCELL Member. New accounts start PENDING until approved."""
    claims = await verify_google_credential(body.credential)
    email = claims["email"].lower()
    sub = claims["sub"]
    name = claims.get("name") or email.split("@")[0]
    requested_role = UserRole(body.requested_role)

    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if user is None:
        if requested_role == UserRole.PCELL_MEMBER:
            if body.pcell_details is None:
                return GoogleLoginResponse(
                    status="DETAILS_REQUIRED", email=email, full_name=name, role=UserRole.PCELL_MEMBER
                )
            d = body.pcell_details
            photo_path = await _save_profile_photo(d.profile_photo_data)
            user = User(
                email=email,
                full_name=d.full_name,
                hashed_password=None,
                google_sub=sub,
                avatar_url=claims.get("picture"),
                profile_image_path=photo_path,
                role=UserRole.PCELL_MEMBER,
                status=UserStatus.PENDING,
            )
            db.add(user)
            await db.flush()
            db.add(
                PcellProfile(
                    user_id=user.id,
                    enrollment_number=d.enrollment_number,
                    course=d.course,
                    branch=d.branch,
                    year_semester=d.year_semester,
                    phone=d.phone,
                )
            )
            db.add(ApprovalRequest(user_id=user.id, requested_role=UserRole.PCELL_MEMBER, status=UserStatus.PENDING))
            return GoogleLoginResponse(
                status="PENDING",
                email=email,
                full_name=user.full_name,
                role=UserRole.PCELL_MEMBER,
                message="PCELL access request sent. You can sign in once the TPO approves it.",
            )

        if body.details is None:
            return GoogleLoginResponse(status="DETAILS_REQUIRED", email=email, full_name=name, role=UserRole.STUDENT)
        user = User(
            email=email,
            full_name=name,
            hashed_password=None,
            google_sub=sub,
            avatar_url=claims.get("picture"),
            role=UserRole.STUDENT,
            status=UserStatus.PENDING,
        )
        db.add(user)
        await db.flush()
        d = body.details
        db.add(
            StudentProfile(
                user_id=user.id, roll_number=d.roll_number.strip(), course=d.course.strip(), batch=d.batch.strip(), phone=d.phone
            )
        )
        db.add(ApprovalRequest(user_id=user.id, requested_role=UserRole.STUDENT, status=UserStatus.PENDING))
        return GoogleLoginResponse(
            status="PENDING",
            email=email,
            full_name=name,
            role=UserRole.STUDENT,
            message="Request sent. You can sign in once PCELL approves it.",
        )

    if user.google_sub and user.google_sub != sub:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This email is linked to a different Google account")
    if user.role != requested_role:
        role_label = "TPO" if user.role == UserRole.TPO else user.role.value.replace("_", " ").title()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This email is registered as {role_label}. Please use the matching sign-in option.",
        )
    if user.status == UserStatus.PENDING:
        msg = (
            "Your PCELL request is still waiting for TPO approval."
            if user.role == UserRole.PCELL_MEMBER
            else "Your request is still waiting for approval."
        )
        return GoogleLoginResponse(
            status="PENDING", email=email, full_name=user.full_name, role=user.role, message=msg
        )
    if user.status == UserStatus.REJECTED:
        detail = (
            "Your PCELL access request was rejected. Contact the TPO."
            if user.role == UserRole.PCELL_MEMBER
            else "Your request was rejected. Contact the placement cell."
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active")

    user.google_sub = sub
    user.avatar_url = claims.get("picture") or user.avatar_url
    token = create_access_token(str(user.id), {"role": user.role.value})
    return GoogleLoginResponse(status="OK", access_token=token, role=user.role, full_name=user.full_name, email=email)


@router.post("/logout", response_model=Msg)
async def logout(_: User = Depends(get_current_user)):
    return Msg(message="Logged out")


@router.get("/me", response_model=UserPublic)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", response_model=Msg)
async def change_password(body: ChangePasswordRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if not user.hashed_password or not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.hashed_password = get_password_hash(body.new_password)
    return Msg(message="Password updated")


@router.post("/forgot-password", response_model=Msg, dependencies=[Depends(rate_limit("forgot", limit=5, window_s=900))])
async def forgot_password(body: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email.lower()))
    user = result.scalar_one_or_none()
    if user:
        token = create_password_reset_token(user.email)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        from datetime import timedelta

        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            )
        )
        # No mail provider is wired up yet: the reset link is logged server-side only, never returned to the client.
        logger.warning("Password reset link for %s: %s/reset-password?token=%s", user.email, get_settings().frontend_url, token)
    return Msg(message="If the account exists, password reset instructions were sent.")


@router.post("/reset-password", response_model=Msg, dependencies=[Depends(rate_limit("reset", limit=10, window_s=900))])
async def reset_password(body: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    try:
        payload = decode_token(body.token)
        if payload.get("type") != "password_reset":
            raise HTTPException(status_code=400, detail="Invalid token")
        email = payload.get("sub")
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid or expired token") from exc

    token_hash = hashlib.sha256(body.token.encode()).hexdigest()
    result = await db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash))
    record = result.scalar_one_or_none()
    if not record or record.used_at:
        raise HTTPException(status_code=400, detail="Invalid or expired token")

    user_result = await db.execute(select(User).where(User.email == email))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.hashed_password = get_password_hash(body.new_password)
    record.used_at = datetime.now(timezone.utc)
    return Msg(message="Password reset successful")
