import asyncio
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, status
from jose import JWTError, jwt
from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

AGENT_ID = "support-assistant"
REQUIRED_ROLE = "agent:support"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore")

    keycloak_server_url: str = "http://localhost:8080"
    keycloak_realm: str = "agent-market"
    keycloak_client_id: str = "agent-market-frontend"
    keycloak_verify_aud: bool = False
    jwks_cache_ttl_seconds: int = 600
    ollama_base_url: str = "http://localhost:11434"
    ollama_llm_model: str = "llama3.1:8b"

    @property
    def keycloak_issuer(self) -> str:
        return f"{self.keycloak_server_url.rstrip('/')}/realms/{self.keycloak_realm}"

    @property
    def keycloak_jwks_url(self) -> str:
        return f"{self.keycloak_issuer}/protocol/openid-connect/certs"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    history: list[dict[str, Any]] = Field(default_factory=list)
    user: dict[str, Any] = Field(default_factory=dict)
    agent_id: str


class AgentChatResponse(BaseModel):
    reply: str


class KeycloakTokenVerifier:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._jwks: dict[str, Any] | None = None
        self._jwks_loaded_at = 0.0
        self._lock = asyncio.Lock()

    async def _load_jwks(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(self.settings.keycloak_jwks_url)
            response.raise_for_status()
            return response.json()

    async def _get_jwks(self) -> dict[str, Any]:
        is_missing = self._jwks is None
        is_stale = (time.time() - self._jwks_loaded_at) > self.settings.jwks_cache_ttl_seconds
        if not (is_missing or is_stale):
            return self._jwks
        async with self._lock:
            is_missing = self._jwks is None
            is_stale = (time.time() - self._jwks_loaded_at) > self.settings.jwks_cache_ttl_seconds
            if is_missing or is_stale:
                self._jwks = await self._load_jwks()
                self._jwks_loaded_at = time.time()
        return self._jwks or {"keys": []}

    async def decode_token(self, token: str) -> dict[str, Any]:
        try:
            unverified_header = jwt.get_unverified_header(token)
        except JWTError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token header: {exc}") from exc
        kid = unverified_header.get("kid")
        if not kid:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token kid")

        jwks = await self._get_jwks()
        key = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if key is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unable to match token key")

        options = {"verify_aud": self.settings.keycloak_verify_aud}
        audience = self.settings.keycloak_client_id if self.settings.keycloak_verify_aud else None
        try:
            return jwt.decode(
                token,
                key,
                algorithms=["RS256", "PS256"],
                audience=audience,
                issuer=self.settings.keycloak_issuer,
                options=options,
            )
        except JWTError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Token verification failed: {exc}") from exc


verifier_singleton: KeycloakTokenVerifier | None = None


def get_verifier(settings: Settings = Depends(get_settings)) -> KeycloakTokenVerifier:
    global verifier_singleton
    if verifier_singleton is None:
        verifier_singleton = KeycloakTokenVerifier(settings)
    return verifier_singleton


def extract_user_roles(claims: dict[str, Any], client_id: str) -> set[str]:
    roles: set[str] = set()
    realm_roles = claims.get("realm_access", {}).get("roles", [])
    if isinstance(realm_roles, list):
        roles.update(r for r in realm_roles if isinstance(r, str))
    resource_roles = claims.get("resource_access", {}).get(client_id, {}).get("roles", [])
    if isinstance(resource_roles, list):
        roles.update(r for r in resource_roles if isinstance(r, str))
    return roles


async def require_claims(
    authorization: str | None = Header(default=None),
    verifier: KeycloakTokenVerifier = Depends(get_verifier),
) -> dict[str, Any]:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Authorization header")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Expected Bearer token")
    return await verifier.decode_token(token)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.llm = ChatOllama(
        model=settings.ollama_llm_model,
        base_url=settings.ollama_base_url,
        temperature=0.2,
    )
    yield


app = FastAPI(title="Support Agent", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "agent": AGENT_ID}


@app.post("/chat", response_model=AgentChatResponse)
async def chat(
    request: AgentChatRequest,
    claims: dict[str, Any] = Depends(require_claims),
    settings: Settings = Depends(get_settings),
) -> AgentChatResponse:
    if request.agent_id != AGENT_ID:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="agent_id mismatch")

    roles = extract_user_roles(claims, settings.keycloak_client_id)
    if REQUIRED_ROLE not in roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Missing role {REQUIRED_ROLE}")

    username = str(claims.get("preferred_username") or request.user.get("username") or "user")
    prompt = (
        "You are a support agent for onboarding and troubleshooting.\n"
        f"User: {username}\n"
        f"User roles: {', '.join(sorted(roles)) if roles else 'none'}\n"
        f"Question: {request.message}\n"
        "Respond clearly and concisely."
    )
    response = app.state.llm.invoke(prompt)
    reply = response.content if hasattr(response, "content") else str(response)
    return AgentChatResponse(reply=reply)
