"""Application configuration with strict validation via Pydantic v2."""

import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "CivicPulse AI - Andhra Pradesh"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_version: str = "1.0.0"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    default_state_code: str = "AP"
    default_state_name: str = "Andhra Pradesh"
    default_timezone: str = "Asia/Kolkata"
    public_base_url: str = "http://localhost:8000"
    cors_allowed_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    # Database
    database_url: str = "sqlite:///./civicpulse_dev.db"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False

    # Cryptography & Tokens
    jwt_secret_key: str = Field(default="dev-only-insecure-change-me-32-chars-minimum")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    hmac_secret_key: str = Field(default="dev-only-hmac-change-me-32-chars-minimum")
    field_encryption_key: str = ""

    # Auth, OTP & MFA
    otp_expire_minutes: int = 10
    otp_max_attempts: int = 5
    claim_token_expire_hours: int = 72
    login_max_failed_attempts: int = 5
    account_lockout_minutes: int = 15
    require_mfa_for_admin_roles: bool = True
    mfa_issuer_name: str = "CivicPulse AI AP"

    # Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_default: str = "120/minute"
    rate_limit_auth: str = "10/minute"
    rate_limit_otp: str = "5/minute"

    # Evidence Storage & Malware Scanning
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: str = "./storage/evidence"
    quarantine_storage_dir: str = "./storage/quarantine"
    max_evidence_size_bytes: int = 10 * 1024 * 1024
    max_evidence_per_complaint: int = 5
    default_evidence_retention_days: int = 2555
    allowed_evidence_mime_types: str = "image/jpeg,image/png,image/webp,application/pdf,video/mp4"

    # S3 / MinIO
    s3_endpoint_url: str = ""
    s3_bucket_name: str = "civicpulse-evidence"
    s3_region: str = "ap-south-1"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_use_ssl: bool = True

    # Malware Scanner
    malware_scanner_backend: Literal["clamav", "signature_fallback"] = "signature_fallback"
    clamav_host: str = "clamav"
    clamav_port: int = 3310
    clamav_timeout_seconds: int = 10

    # Notifications
    sms_provider: Literal["sandbox", "msg91", "twilio", "webhook"] = "sandbox"
    sms_sender_id: str = "CIVCAP"
    sms_api_key: str = ""
    sms_webhook_url: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""

    email_provider: Literal["sandbox", "smtp", "ses"] = "sandbox"
    email_from: str = "noreply@civicpulse.ap.gov.in.invalid"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    push_provider: Literal["sandbox", "fcm"] = "sandbox"
    fcm_project_id: str = ""
    fcm_service_account_json_path: str = ""

    whatsapp_provider: Literal["sandbox", "meta_cloud", "twilio_whatsapp", "webhook"] = "sandbox"
    whatsapp_api_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_webhook_secret: str = ""
    whatsapp_webhook_url: str = ""
    whatsapp_from_number: str = ""

    # SLA & Scheduler
    sla_worker_interval_seconds: int = 60
    sla_warning_threshold_ratio: float = 0.75
    auto_escalate_overdue: bool = True

    # GIS
    gis_default_srid: int = 4326
    gis_authoritative_boundaries_path: str = ""

    # Observability
    log_level: str = "INFO"
    enable_metrics: bool = True
    metrics_bearer_token: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def allowed_mime_types_set(self) -> set[str]:
        return {m.strip().lower() for m in self.allowed_evidence_mime_types.split(",") if m.strip()}

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @field_validator("jwt_secret_key", "hmac_secret_key")
    @classmethod
    def validate_secret_length(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("Secret keys must be at least 32 characters long")
        return v

    @model_validator(mode="after")
    def validate_production_guards(self) -> "Settings":
        if os.getenv("VERCEL") and self.app_env != "production":
            tmp_root = Path(tempfile.gettempdir())
            if self.database_url == "sqlite:///./civicpulse_dev.db":
                self.database_url = f"sqlite:///{(tmp_root / 'civicpulse_vercel.db').as_posix()}"
            if self.local_storage_dir == "./storage/evidence":
                self.local_storage_dir = str(tmp_root / "civicpulse_evidence")
            if self.quarantine_storage_dir == "./storage/quarantine":
                self.quarantine_storage_dir = str(tmp_root / "civicpulse_quarantine")
        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if "change-me" in self.jwt_secret_key or "REPLACE_WITH" in self.jwt_secret_key:
                raise ValueError("JWT_SECRET_KEY must be set to a strong secret in production")
            if "change-me" in self.hmac_secret_key or "REPLACE_WITH" in self.hmac_secret_key:
                raise ValueError("HMAC_SECRET_KEY must be set to a strong secret in production")
            if not self.is_postgres:
                raise ValueError("Production environment requires PostgreSQL/PostGIS DATABASE_URL")
            if not self.field_encryption_key:
                raise ValueError("FIELD_ENCRYPTION_KEY is required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
