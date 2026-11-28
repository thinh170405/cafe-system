import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

from seed_inventory import seed_inventory

GROUPS = {
    "Cà phê": {
        "Cà phê đen": 25000,
        "Cà phê sữa": 29000,
        "Bạc xỉu": 32000,
        "Cappuccino": 45000,
    },
    "Trà": {"Trà đào": 39000, "Trà vải": 39000},
    "Sinh tố": {"Sinh tố bơ": 49000},
    "Bánh": {"Bánh tiramisu": 52000},
}


def seed(client: httpx.Client) -> None:
    """Populate the demo catalog and staff accounts through the gateway."""
    photos = json.loads(
        (
            Path(__file__).resolve().parents[1] / "frontend/pos/demoPhotos.json"
        ).read_text(encoding="utf-8")
    )

    def request(method: str, path: str, **kwargs: object) -> httpx.Response:
        response = client.request(method, path, **kwargs)
        response.raise_for_status()
        return response

    tokens = request(
        "POST",
        "/auth/login",
        json={
            "username": os.environ["ADMIN_USERNAME"],
            "password": os.environ["ADMIN_PASSWORD"],
        },
    ).json()
    client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
    users = {user["username"] for user in request("GET", "/users").json()}
    for role in ("cashier", "waiter", "barista"):
        username = f"{role}1"
        if username not in users:
            request(
                "POST",
                "/users",
                json={
                    "username": username,
                    "password": os.environ["DEMO_USER_PASSWORD"],
                    "role": role,
                    "full_name": username,
                },
            )

    categories = {
        row["name"]: row["id"] for row in request("GET", "/menu/categories").json()
    }
    products = {
        (row["category_id"], row["name"])
        for row in request("GET", "/menu/products").json()
    }
    for order, (category, items) in enumerate(GROUPS.items(), start=1):
        category_id = categories.get(category)
        if category_id is None:
            category_id = request(
                "POST", "/menu/categories", json={"name": category, "sort_order": order}
            ).json()["id"]
        for name, price in items.items():
            if (category_id, name) not in products:
                request(
                    "POST",
                    "/menu/products",
                    json={
                        "category_id": category_id,
                        "name": name,
                        "base_price": price,
                        "image_url": photos[name],
                    },
                )


if __name__ == "__main__":
    load_dotenv()
    gateway = os.getenv("GATEWAY_URL", "http://127.0.0.1")
    with httpx.Client(base_url=f"{gateway.rstrip('/')}/api", timeout=10) as client:
        seed(client)
        seed_inventory(client)
    print("Demo seed complete")
