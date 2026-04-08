import json
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from .models import AgentConfig


class AgentRegistry:
    def __init__(self, config_path: str) -> None:
        self.config_path = Path(config_path)
        self._agents: dict[str, AgentConfig] = {}
        self.reload()

    def reload(self) -> None:
        if not self.config_path.exists():
            raise FileNotFoundError(f"Agent config not found: {self.config_path}")
        raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("agents.json must contain a JSON array")
        self._agents = {agent.id: agent for agent in (AgentConfig.model_validate(item) for item in raw)}

    def all(self) -> list[AgentConfig]:
        return list(self._agents.values())

    def get(self, agent_id: str) -> AgentConfig:
        agent = self._agents.get(agent_id)
        if agent is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
        return agent


def user_can_access_agent(agent: AgentConfig, user_roles: set[str]) -> bool:
    if not agent.required_roles:
        return True
    return any(role in user_roles for role in agent.required_roles)


def require_agent_access(agent: AgentConfig, user_roles: set[str]) -> None:
    if user_can_access_agent(agent, user_roles):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Missing required role for agent '{agent.id}'",
    )


def normalize_agent_response(payload: Any) -> tuple[str, dict[str, Any] | None]:
    if isinstance(payload, dict):
        if isinstance(payload.get("reply"), str):
            return payload["reply"], payload
        if isinstance(payload.get("message"), str):
            return payload["message"], payload
        return json.dumps(payload, ensure_ascii=True), payload
    if isinstance(payload, list):
        return json.dumps(payload, ensure_ascii=True), {"items": payload}
    return str(payload), None
