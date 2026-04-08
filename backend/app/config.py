from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "agent-marketplace-backend"
    app_env: str = "dev"

    keycloak_server_url: str = "http://localhost:8080"
    keycloak_realm: str = "agent-market"
    keycloak_client_id: str = "agent-market-frontend"
    keycloak_verify_aud: bool = False

    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    agent_config_path: str = str((Path(__file__).resolve().parents[1] / "agents.json"))
    jwks_cache_ttl_seconds: int = 600

    @property
    def keycloak_issuer(self) -> str:
        return f"{self.keycloak_server_url.rstrip('/')}/realms/{self.keycloak_realm}"

    @property
    def keycloak_jwks_url(self) -> str:
        return f"{self.keycloak_issuer}/protocol/openid-connect/certs"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
