import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.access import failure
from app.core.config import settings
from app.core.http import correlation_id


class MenuUnavailable(Exception):
    pass


class Option(BaseModel):
    id: UUID
    type: str
    name: str
    extra_price: Decimal


class Product(BaseModel):
    id: UUID
    name: str
    base_price: Decimal
    is_available: bool
    options: list[Option]


class MenuClient:
    """Count failed calls and allow a single recovery probe after the cooldown."""

    def __init__(self) -> None:
        self.client: httpx.AsyncClient | None = None
        self.failures = 0
        self.opened_at: datetime | None = None
        self.probing = False
        self.lock = asyncio.Lock()

    @retry(
        retry=retry_if_exception_type(MenuUnavailable),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.1, max=0.5),
        reraise=True,
    )
    async def fetch(self, product_id: UUID, role: str, user_id: UUID) -> httpx.Response:
        assert self.client is not None
        try:
            response = await self.client.get(
                f"/menu/products/{product_id}",
                headers={
                    "X-User-Id": str(user_id),
                    "X-User-Role": role,
                    "X-Correlation-Id": correlation_id.get(),
                },
            )
        except httpx.RequestError as exc:
            raise MenuUnavailable from exc
        if response.status_code != 404 and response.status_code != 200:
            raise MenuUnavailable
        return response

    async def get(self, product_id: UUID, role: str, user_id: UUID) -> Product:
        async with self.lock:
            is_probe = self.opened_at is not None
            if is_probe and (
                self.probing
                or datetime.now(timezone.utc) - self.opened_at < timedelta(seconds=30)
            ):
                raise failure(503, "MENU_UNAVAILABLE", "Menu service is unavailable")
            if is_probe:
                self.probing = True
        try:
            response = await self.fetch(product_id, role, user_id)
            details = (
                Product.model_validate_json(response.content)
                if response.status_code == 200
                else None
            )
        except (MenuUnavailable, ValidationError) as exc:
            async with self.lock:
                self.failures += 1
                if is_probe or self.failures >= 5:
                    self.opened_at = datetime.now(timezone.utc)
            raise failure(
                503, "MENU_UNAVAILABLE", "Menu service is unavailable"
            ) from exc
        else:
            async with self.lock:
                if is_probe or self.opened_at is None:
                    self.failures = 0
                    self.opened_at = None
            if details is None:
                raise failure(404, "PRODUCT_NOT_FOUND", "Product not found in menu")
            return details
        finally:
            if is_probe:
                async with self.lock:
                    self.probing = False

    async def start(self) -> None:
        self.client = httpx.AsyncClient(base_url=settings.menu_service_url, timeout=1.5)

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()


menu = MenuClient()
