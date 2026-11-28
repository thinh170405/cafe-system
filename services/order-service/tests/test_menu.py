from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from app.clients.menu import MenuClient, MenuUnavailable


async def test_circuit_opens_and_recovers(monkeypatch: pytest.MonkeyPatch) -> None:
    menu = MenuClient()
    product_id = uuid4()
    calls = 0
    is_down = True

    async def fetch(*args: object) -> httpx.Response:
        nonlocal calls
        calls += 1
        if is_down:
            raise MenuUnavailable
        return httpx.Response(
            200,
            json={
                "id": str(product_id),
                "name": "Coffee",
                "base_price": "25000.00",
                "is_available": True,
                "options": [],
            },
        )

    monkeypatch.setattr(menu, "fetch", fetch)
    for _ in range(6):
        with pytest.raises(HTTPException) as error:
            await menu.get(product_id, "cashier", uuid4())
        assert error.value.status_code == 503
    assert calls == 5

    is_down = False
    menu.opened_at = datetime.now(timezone.utc) - timedelta(seconds=31)
    assert (await menu.get(product_id, "cashier", uuid4())).id == product_id
    assert menu.failures == 0
    assert menu.opened_at is None
