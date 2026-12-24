"""AI Placement Assistant endpoint. Any signed-in, active user may ask; tools scope data to that user."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.assistant import answer
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit
from app.dependencies.auth import RequireStudent
from app.models.user import User

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)

    @field_validator("messages")
    @classmethod
    def last_is_user(cls, v: list[ChatMessage]) -> list[ChatMessage]:
        if v[-1].role != "user":
            raise ValueError("the last message must be from the user")
        return v


class Source(BaseModel):
    type: str
    id: int
    label: str
    path: str


class ChatOut(BaseModel):
    answer: str
    sources: list[Source]
    tools_used: list[str]
    mode: Literal["llm", "rules"]


@router.get("/status")
async def assistant_status(_: User = RequireStudent):
    return {"mode": "llm" if get_settings().anthropic_api_key else "rules"}


@router.post("/chat", response_model=ChatOut, dependencies=[Depends(rate_limit("assistant", limit=30, window_s=300))])
async def chat(body: ChatIn, db: AsyncSession = Depends(get_db), user: User = RequireStudent):
    # Keep only the recent turns: enough context for follow-ups, bounded cost.
    history = [m.model_dump() for m in body.messages[-10:]]
    while history and history[0]["role"] != "user":
        history.pop(0)
    return await answer(history, db, user)
