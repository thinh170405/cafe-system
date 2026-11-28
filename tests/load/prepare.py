"""Prepare demo fixtures in the benchmark project."""

import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    load_dotenv(ROOT / ".env")
    host = os.getenv("LOAD_HOST", "http://127.0.0.1:18080").rstrip("/")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/seed_demo.py")],
        cwd=ROOT,
        env={**os.environ, "GATEWAY_URL": host},
        check=True,
    )
    with httpx.Client(base_url=host + "/api/", timeout=30) as client:
        login = client.post(
            "auth/login",
            json={
                "username": os.environ["ADMIN_USERNAME"],
                "password": os.environ["ADMIN_PASSWORD"],
            },
        )
        client.headers["Authorization"] = (
            "Bearer " + login.raise_for_status().json()["access_token"]
        )
        products = client.get("menu/products").raise_for_status().json()
        product = next(p["id"] for p in products if p["name"] == "Cà phê sữa")
        recipe = (
            client.get(f"inventory/recipes/{product}")
            .raise_for_status()
            .json()["ingredients"]
        )
        stock = {
            i["id"]: Decimal(i["stock_quantity"])
            for i in client.get("inventory/ingredients").raise_for_status().json()
        }
        for line in recipe:
            key = line["ingredient_id"]
            extra = Decimal(line["quantity"]) * 10000 - stock[key]
            if extra > 0:
                client.post(
                    f"inventory/ingredients/{key}/import", json={"quantity": str(extra)}
                ).raise_for_status()
        print("Prepared stock for 10,000 orders.")


if __name__ == "__main__":
    main()
