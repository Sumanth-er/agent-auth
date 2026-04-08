import asyncio
import time
from typing import Any

import httpx
from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt

from .config import Settings, get_settings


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
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token header: {exc}",
            ) from exc

        kid = unverified_header.get("kid")
        if not kid:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token kid")

        jwks = await self._get_jwks()
        key = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if key is None:
            self._jwks = None
            jwks = await self._get_jwks()
            key = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
            if key is None:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unable to match token key")

        options = {"verify_aud": self.settings.keycloak_verify_aud}
        audience = self.settings.keycloak_client_id if self.settings.keycloak_verify_aud else None
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256", "PS256"],
                audience=audience,
                issuer=self.settings.keycloak_issuer,
                options=options,
            )
            return claims
        except JWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token verification failed: {exc}",
            ) from exc


def extract_user_roles(claims: dict[str, Any], client_id: str) -> set[str]:
    roles: set[str] = set()

    realm_roles = claims.get("realm_access", {}).get("roles", [])
    if isinstance(realm_roles, list):
        roles.update(r for r in realm_roles if isinstance(r, str))

    resource_roles = claims.get("resource_access", {}).get(client_id, {}).get("roles", [])
    if isinstance(resource_roles, list):
        roles.update(r for r in resource_roles if isinstance(r, str))

    direct_agents = claims.get("agents", [])
    if isinstance(direct_agents, list):
        roles.update(r for r in direct_agents if isinstance(r, str))

    return roles


verifier_singleton: KeycloakTokenVerifier | None = None


def get_verifier(settings: Settings = Depends(get_settings)) -> KeycloakTokenVerifier:
    global verifier_singleton
    if verifier_singleton is None:
        verifier_singleton = KeycloakTokenVerifier(settings)
    return verifier_singleton


async def get_token_claims(
    authorization: str | None = Header(default=None),
    verifier: KeycloakTokenVerifier = Depends(get_verifier),
) -> dict[str, Any]:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Authorization header")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Expected Bearer token")

    claims = await verifier.decode_token(token)
    claims["__raw_token__"] = token
    return claims
