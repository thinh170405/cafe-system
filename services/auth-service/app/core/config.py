from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    admin_username: str = ""
    admin_password: str = ""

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
