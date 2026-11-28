from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    service_name: str = "notification-service"
    rabbitmq_url: str = ""
    redis_url: str = "redis://redis:6379/0"
    auth_verify_url: str = "http://auth-service:8000/auth/verify"


settings = Settings()
