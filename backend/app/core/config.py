from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "dev-secret-change-in-production"
DEFAULT_TPO_PASSWORD = "Tpo@12345"
# Placeholder values shipped in .env.example; treated the same as the built-in defaults.
_INSECURE_SECRET_KEYS = {DEFAULT_SECRET_KEY, "change-me-to-a-long-random-string", ""}
PRODUCTION_ENVIRONMENTS = {"production", "prod"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,  # never echo secrets from the environment in startup errors
    )

    # Set ENVIRONMENT=production on the deployed API. Startup then fails if secrets are still the dev defaults.
    environment: str = "development"

    database_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/placement_portal"
    )
    database_url_sync: str = (
        "postgresql://postgres:postgres@localhost:5432/placement_portal"
    )
    secret_key: str = DEFAULT_SECRET_KEY
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    supabase_storage_bucket: str = "placement-portal"

    use_local_storage: bool = True
    local_storage_path: str = "./uploads"

    max_upload_size_mb: int = 5
    seed_demo_data: bool = False

    # Google OAuth client ID (Google Cloud Console > Credentials > OAuth client ID, type "Web application").
    google_client_id: str | None = None

    # Credentials used by `python -m scripts.create_tpo`. Change the password before deploying.
    tpo_email: str = "tpo@iips.edu.in"
    tpo_password: str = DEFAULT_TPO_PASSWORD

    # AI Placement Assistant. With no API key the assistant still answers from the database using rule-based
    # intent matching; with a key it uses Claude tool calling over the same read-only, permission-scoped tools.
    anthropic_api_key: str | None = None
    ai_model: str = "claude-haiku-5-5"
    ai_max_tool_rounds: int = 5

    # Campus-only access. Centre = IIPS DAVV map pin. Set GEOFENCE_ENABLED=false to work from outside campus.
    geofence_enabled: bool = True
    campus_latitude: float = 22.6884251
    campus_longitude: float = 75.876705
    campus_radius_m: int = 1000
    campus_pass_minutes: int = 15

    # Rate limiting on auth endpoints. Set TRUST_PROXY_HEADERS=true only when behind a proxy that sets X-Forwarded-For.
    rate_limit_enabled: bool = True
    trust_proxy_headers: bool = False

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() in PRODUCTION_ENVIRONMENTS

    @model_validator(mode="after")
    def _refuse_default_secrets_in_production(self) -> "Settings":
        if not self.is_production:
            return self
        problems = []
        if self.secret_key in _INSECURE_SECRET_KEYS:
            problems.append("SECRET_KEY")
        if self.tpo_password == DEFAULT_TPO_PASSWORD:
            problems.append("TPO_PASSWORD")
        if problems:
            raise ValueError(
                f"ENVIRONMENT={self.environment} but {', '.join(problems)} still use the development default. "
                "Set real values in the environment before starting the API."
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
