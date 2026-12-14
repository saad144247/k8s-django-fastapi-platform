from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    aws_region: str = "us-east-1"
    postgres_db: str = "platform_db"
    postgres_user: str = "platform_admin"
    postgres_password: str = "change_me_strong_password"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    pgbouncer_host: str | None = None
    pgbouncer_port: int | None = None

    celery_broker_backend: str = "redis"
    redis_url: str = "redis://localhost:6379/0"
    redis_result_backend: str = "redis://localhost:6379/1"
    sqs_queue_url: str = ""
    s3_artifacts_bucket: str = "platform-artifacts-bucket"

    @property
    def effective_db_host(self) -> str:
        return self.pgbouncer_host or self.postgres_host

    @property
    def effective_db_port(self) -> int:
        return self.pgbouncer_port or self.postgres_port

    @property
    def psycopg_dsn(self) -> str:
        return (
            f"dbname={self.postgres_db} user={self.postgres_user} "
            f"password={self.postgres_password} host={self.effective_db_host} "
            f"port={self.effective_db_port}"
        )


@lru_cache
def get_worker_settings() -> WorkerSettings:
    return WorkerSettings()