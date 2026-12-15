from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://agent:agent@localhost:5433/agentDB"
    identity_grpc_target: str = "localhost:9090"
    internal_grpc_token: str = "local-development-internal-token-123456"
    workspace_api_url: str = "http://localhost:9000"
    collaboration_api_url: str = "http://localhost:8090"
    jwt_public_key_path: str = "secrets/jwt-public.pem"
    jwt_issuer: str = "http://localhost:8080"
    jwt_audience: str = "conflux-api"
    cors_allowed_origins: list[str] = ["http://localhost:5173", "http://localhost:1420"]

    # Budget defaults (micro-USD)
    budget_per_run_micro_usd: int = 250_000  # $0.25
    budget_per_task_micro_usd: int = 2_000_000  # $2.00
    budget_per_team_day_micro_usd: int = 10_000_000  # $10.00

    # Worker pool
    worker_pool_size: int = 8
    worker_lease_seconds: int = 30
    control_lease_seconds: int = 60
    run_deadline_seconds: int = 180
    queue_timeout_seconds: int = 120

    # SSE
    sse_keepalive_seconds: int = 15
    sse_replay_batch_size: int = 128

    # Share previews
    share_preview_ttl_seconds: int = 600  # 10 minutes

    model_config = {"env_prefix": "", "case_sensitive": False}


@lru_cache
def get_settings() -> Settings:
    return Settings()
