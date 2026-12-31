import os
from typing import List, Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "extra": "ignore"}

    ENVIRONMENT: str = "development"
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://hr_admin:hr_secure_password_2026@127.0.0.1:5432/hr_conflict_db"
    )
    
    # Hosted LLM API configuration
    LLM_PROVIDER: str = "gemini"  # "gemini" or "openai"
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-1.5-pro"
    
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    LLM_TIMEOUT_SECONDS: float = 25.0
    LLM_MAX_RETRIES: int = 1

    # Embedding Model
    EMBEDDING_MODEL_NAME: str = "all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384

    # Similarity Thresholds & Result Classification (High / Medium / Low)
    PROBLEM_SOLVER_SIMILARITY_THRESHOLD: float = 0.35
    POLICY_MIN_SIMILARITY_THRESHOLD: float = 0.25
    SIMILAR_CASE_THRESHOLD: float = 0.35
    SIMILARITY_HIGH_MIN: float = 0.50
    SIMILARITY_MEDIUM_MIN: float = 0.35

    # Phase 4: JWT Auth & RBAC
    JWT_SECRET_KEY: str = "dev-resolvai-secret-key-change-in-production-2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480
    DEMO_DEFAULT_PASSWORD: str = "resolvai2026"
    ADMIN_DEFAULT_PASSWORD: Optional[str] = None

    # SLA Windows (hours by severity, plus optional seconds-level demo overrides)
    SLA_HOURS_SEVERE: float = 4.0
    SLA_HOURS_MODERATE: float = 24.0
    SLA_HOURS_MINOR: float = 72.0
    SLA_SECONDS_OVERRIDE: Optional[int] = None
    SLA_SECONDS_SEVERE: Optional[int] = None
    SLA_SECONDS_MODERATE: Optional[int] = None
    SLA_SECONDS_MINOR: Optional[int] = None
    SLA_CHECK_INTERVAL_SECONDS: int = 300  # 5 minutes

    # Phase 5: Notifications (Slack webhook + SMTP behind notify())
    NOTIFICATION_BACKEND: str = "console"  # "console" (no-op for tests/dev) | "live"
    SLACK_WEBHOOK_URL: Optional[str] = None
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM: str = "resolvai@company.org"
    HR_ESCALATION_EMAIL: str = "hr-escalations@company.org"

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ]


settings = Settings()

_WEAK_JWT_SECRETS = {
    "",
    "dev-resolvai-secret-key-change-in-production-2026",
    "change-me-to-a-long-random-secret",
}
if settings.ENVIRONMENT.strip().lower() == "production" and (
    settings.JWT_SECRET_KEY.strip() in _WEAK_JWT_SECRETS or len(settings.JWT_SECRET_KEY.strip()) < 32
):
    raise ValueError(
        "SECURITY ERROR: In production, JWT_SECRET_KEY must be set to a strong random secret of at least 32 characters."
    )
