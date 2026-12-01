from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    full_name: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class SignupDetails(BaseModel):
    """What a first-time student tells PCELL so they can verify the request."""

    roll_number: str = Field(min_length=1, max_length=64)
    course: str = Field(min_length=1, max_length=128)
    batch: str = Field(min_length=1, max_length=32)
    phone: str | None = Field(default=None, max_length=32)


class PcellSignupDetails(BaseModel):
    """Required details submitted by a first-time PCELL Member before TPO approval."""

    full_name: str = Field(min_length=1, max_length=255)
    enrollment_number: str = Field(min_length=1, max_length=64)
    course: str = Field(min_length=1, max_length=128)
    branch: str = Field(min_length=1, max_length=128)
    year_semester: str = Field(min_length=1, max_length=64)
    phone: str = Field(min_length=10, max_length=32)
    profile_photo_data: str | None = None

    @field_validator("full_name", "enrollment_number", "course", "branch", "year_semester")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("This field is required")
        return cleaned

    @field_validator("phone")
    @classmethod
    def _validate_phone(cls, v: str) -> str:
        cleaned = v.strip()
        digits = [c for c in cleaned if c.isdigit()]
        if len(digits) < 10 or len(digits) > 15:
            raise ValueError("Enter a valid 10 to 15 digit mobile number")
        return cleaned


class GoogleLoginRequest(BaseModel):
    credential: str  # Google ID token from the "Sign in with Google" button
    requested_role: Literal["STUDENT", "PCELL_MEMBER"] = "STUDENT"
    details: SignupDetails | None = None
    pcell_details: PcellSignupDetails | None = None


class GoogleLoginResponse(BaseModel):
    # OK -> access_token set | DETAILS_REQUIRED -> first visit, ask for details | PENDING -> waiting for PCELL/TPO
    status: str
    message: str | None = None
    email: str | None = None
    full_name: str | None = None
    access_token: str | None = None
    token_type: str = "bearer"
    role: UserRole | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8)


class UserPublic(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    role: UserRole

    model_config = {"from_attributes": True}
