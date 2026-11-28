from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    service_name: str = "fastapi-service"
    database_url: str | None = None
    database_name: str = "auth_db"
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = ""
    postgres_password: str = ""
    rabbitmq_url: str = ""
    redis_url: str = "redis://redis:6379/0"


settings = Settings()
