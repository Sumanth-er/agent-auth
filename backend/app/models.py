from typing import Any

from pydantic import BaseModel, Field


class AgentConfig(BaseModel):
    id: str
    name: str
    details: str
    endpoint: str
    required_roles: list[str] = Field(default_factory=list)
    forward_user_token: bool = True
    timeout_seconds: float = 30.0


class AgentPublic(BaseModel):
    id: str
    name: str
    details: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    history: list[dict[str, Any]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: str
    raw: dict[str, Any] | None = None
