from typing import Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(min_length=1)
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    s3_endpoint_url: str = Field(min_length=1)
    s3_public_endpoint_url: str = Field(min_length=1)
    s3_bucket_name: str = Field(min_length=1)
    aws_access_key_id: str = Field(min_length=1)
    aws_secret_access_key: str = Field(min_length=1)
    aws_region: str = "us-east-1"
    s3_presigned_url_ttl_seconds: int = Field(default=60, gt=0, le=3600)
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, gt=0)


try:
    settings = Settings()
except ValidationError as exc:
    raise RuntimeError(
        "Invalid or missing configuration. Copy .env.example to .env, "
        "then set DATABASE_URL, a JWT_SECRET_KEY of at least 32 characters, "
        "and S3/Floci storage variables."
    ) from exc


# Export module-level constants for existing imports.
DATABASE_URL = settings.database_url
JWT_SECRET_KEY = settings.jwt_secret_key
JWT_ALGORITHM = settings.jwt_algorithm
ACCESS_TOKEN_EXPIRE_MINUTES = settings.access_token_expire_minutes
LOG_LEVEL = settings.log_level
