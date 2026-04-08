from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from .agents import AgentRegistry, normalize_agent_response, require_agent_access, user_can_access_agent
from .auth import extract_user_roles, get_token_claims
from .config import Settings, get_settings
from .models import AgentPublic, ChatRequest, ChatResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.agent_registry = AgentRegistry(settings.agent_config_path)
    yield


app = FastAPI(title="Agent Marketplace API", version="0.1.0", lifespan=lifespan)
settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_registry() -> AgentRegistry:
    return app.state.agent_registry


@app.get("/health")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/me")
async def me(
    claims: dict[str, Any] = Depends(get_token_claims),
    app_settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    roles = sorted(extract_user_roles(claims, app_settings.keycloak_client_id))
    return {
        "sub": claims.get("sub"),
        "username": claims.get("preferred_username"),
        "roles": roles,
    }


@app.get("/api/agents", response_model=list[AgentPublic])
async def list_agents(
    claims: dict[str, Any] = Depends(get_token_claims),
    app_settings: Settings = Depends(get_settings),
    registry: AgentRegistry = Depends(get_registry),
) -> list[AgentPublic]:
    user_roles = extract_user_roles(claims, app_settings.keycloak_client_id)
    visible = [agent for agent in registry.all() if user_can_access_agent(agent, user_roles)]
    return [AgentPublic(id=agent.id, name=agent.name, details=agent.details) for agent in visible]


@app.post("/api/agents/{agent_id}/chat", response_model=ChatResponse)
async def chat_with_agent(
    agent_id: str,
    request: ChatRequest,
    claims: dict[str, Any] = Depends(get_token_claims),
    app_settings: Settings = Depends(get_settings),
    registry: AgentRegistry = Depends(get_registry),
) -> ChatResponse:
    user_roles = extract_user_roles(claims, app_settings.keycloak_client_id)
    agent = registry.get(agent_id)
    require_agent_access(agent, user_roles)

    payload = {
        "message": request.message,
        "history": request.history,
        "user": {
            "id": claims.get("sub"),
            "username": claims.get("preferred_username"),
            "roles": sorted(user_roles),
        },
        "agent_id": agent.id,
    }
    headers: dict[str, str] = {"Content-Type": "application/json"}

    if agent.forward_user_token and isinstance(claims.get("__raw_token__"), str):
        headers["Authorization"] = f"Bearer {claims['__raw_token__']}"

    try:
        async with httpx.AsyncClient(timeout=agent.timeout_seconds) as client:
            downstream = await client.post(agent.endpoint, json=payload, headers=headers)
            downstream.raise_for_status()
            data = downstream.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Agent endpoint returned HTTP {exc.response.status_code}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to reach agent endpoint: {exc}",
        ) from exc
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Agent endpoint did not return JSON",
        )

    reply, raw = normalize_agent_response(data)
    return ChatResponse(reply=reply, raw=raw)


@app.post("/api/admin/reload-agents")
async def reload_agents(
    claims: dict[str, Any] = Depends(get_token_claims),
    app_settings: Settings = Depends(get_settings),
    registry: AgentRegistry = Depends(get_registry),
) -> dict[str, str]:
    user_roles = extract_user_roles(claims, app_settings.keycloak_client_id)
    if "admin:agents" not in user_roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Missing admin:agents role")
    registry.reload()
    return {"status": "reloaded"}


@app.post("/internal/mock-agent")
async def mock_agent(payload: dict[str, Any]) -> dict[str, str]:
    message = str(payload.get("message", "")).strip()
    username = payload.get("user", {}).get("username", "user")
    return {"reply": f"Mock agent response for {username}: {message}"}
