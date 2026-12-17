import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    """All fields loaded from .env via python-dotenv."""

    database_url: str = os.environ["DATABASE_URL"]
    identity_grpc_target: str = os.environ["IDENTITY_GRPC_TARGET"]
    internal_grpc_token: str = os.environ["INTERNAL_GRPC_TOKEN"]
    workspace_api_url: str = os.environ["WORKSPACE_API_URL"]
    collaboration_api_url: str = os.environ["COLLABORATION_API_URL"]
    jwt_public_key_path: str = os.environ["JWT_PUBLIC_KEY_PATH"]
    jwt_issuer: str = os.environ["JWT_ISSUER"]
    jwt_audience: str = os.environ["JWT_AUDIENCE"]
    cors_allowed_origins: str = os.environ["CORS_ALLOWED_ORIGINS"]

    @property
    def cors_origins_list(self) -> list[str]:
        return [s.strip() for s in self.cors_allowed_origins.split(",") if s.strip()]

    budget_per_run_micro_usd: int = int(os.environ.get("BUDGET_PER_RUN_MICRO_USD", "250000"))
    budget_per_task_micro_usd: int = int(os.environ.get("BUDGET_PER_TASK_MICRO_USD", "2000000"))
    budget_per_team_day_micro_usd: int = int(os.environ.get("BUDGET_PER_TEAM_DAY_MICRO_USD", "10000000"))

    worker_pool_size: int = 8
    worker_lease_seconds: int = 30
    control_lease_seconds: int = 60
    run_deadline_seconds: int = 180
    queue_timeout_seconds: int = 120

    sse_keepalive_seconds: int = 15
    sse_replay_batch_size: int = 128

    share_preview_ttl_seconds: int = 600

    model_config = {"env_prefix": "", "case_sensitive": False, "env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
