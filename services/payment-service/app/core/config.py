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
    order_service_url: str = "http://order-service:8000"
    vnpay_tmn_code: str = ""
    vnpay_hash_secret: SecretStr = SecretStr("")
    vnpay_pay_url: HttpUrl = HttpUrl(
        "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    )
    vnpay_query_url: HttpUrl = HttpUrl(
        "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
    )
    vnpay_return_url: HttpUrl | None = None
    vnpay_server_ip: IPvAnyAddress = IPv4Address("127.0.0.1")
    demo_qr_enabled: bool = False

    @property
    def vnpay_enabled(self) -> bool:
        return bool(
            self.vnpay_tmn_code
            and self.vnpay_hash_secret.get_secret_value()
            and self.vnpay_return_url
        )


settings = Settings()
