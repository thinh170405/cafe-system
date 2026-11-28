from pydantic import HttpUrl, SecretStr, IPvAnyAddress
from ipaddress import IPv4Address
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    service_name: str = "payment-service"
    database_url: str | None = None
    database_name: str = "payment_db"
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = ""
    postgres_password: str = ""
    rabbitmq_url: str = ""
    vnpay_tmn_code: str = ""
    vnpay_hash_secret: SecretStr = SecretStr("")
    vnpay_return_url: HttpUrl | None = None
    vnpay_server_ip: IPvAnyAddress = IPv4Address("127.0.0.1")

    @property
    def vnpay_enabled(self) -> bool:
        return bool(
            self.vnpay_tmn_code
            and self.vnpay_hash_secret.get_secret_value()
            and self.vnpay_return_url
        )


settings = Settings()
