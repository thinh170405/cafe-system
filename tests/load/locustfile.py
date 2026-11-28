"""Create orders through ForwardAuth and observe inventory confirmations through HTTP."""

import json
import os
import random
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import gevent
import requests
from dotenv import load_dotenv
from locust import HttpUser, between, events, task
from locust.env import Environment

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


@events.init.add_listener
def configure(environment: Environment, **kwargs: object) -> None:
    host = (environment.host or OrderUser.host).rstrip("/") + "/api/"
    with requests.Session() as client:
        login = client.post(
            host + "auth/login",
            json={"username": "cashier1", "password": os.environ["DEMO_USER_PASSWORD"]},
            timeout=30,
        )
        login.raise_for_status()
        environment.auth_headers = {
            "Authorization": "Bearer " + login.json()["access_token"]
        }
        client.headers.update(environment.auth_headers)
        products = client.get(host + "menu/products", timeout=30)
        products.raise_for_status()
        environment.product = next(
            p["id"] for p in products.json() if p["name"] == "Cà phê sữa"
        )
        tables = client.get(host + "tables", timeout=30)
        tables.raise_for_status()
        environment.tables = [t["id"] for t in tables.json() if t["zone"] in ("A", "B")]
        if not environment.tables:
            raise ValueError("Missing benchmark tables")

    def record_peak(user_count: int, **kwargs: object) -> None:
        environment.peak = max(environment.peak, user_count)

    environment.events.spawning_complete.add_listener(record_peak)


@events.test_start.add_listener
def start(environment: Environment, **kwargs: object) -> None:
    environment.run_id = "locust-" + uuid4().hex
    environment.counts = Counter()
    environment.started = time.monotonic()
    environment.peak = 0


class OrderUser(HttpUser):
    host = "http://127.0.0.1:18080"
    wait_time = between(1, 2)

    @task
    def place_order(self) -> None:
        env = self.environment
        body = {
            "table_id": random.choice(env.tables),
            "note": env.run_id,
            "items": [{"product_id": env.product, "quantity": 1}],
        }
        with self.client.post(
            "/api/orders",
            headers=env.auth_headers,
            json=body,
            timeout=15,
            name="POST /api/orders",
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"Create returned {response.status_code}")
                return
            order_id = response.json()["id"]
            env.counts["accepted"] += 1
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            gevent.sleep(1)
            with self.client.get(
                f"/api/orders/{order_id}",
                headers=env.auth_headers,
                timeout=15,
                name="GET /api/orders/{id}",
                catch_response=True,
            ) as response:
                if response.status_code != 200:
                    response.failure(f"Read returned {response.status_code}")
                    return
                status = response.json()["status"]
            if status != "PENDING":
                env.counts[status] += 1
                return
        env.counts["poll_deadline"] += 1


@events.test_stopping.add_listener
def record(environment: Environment, **kwargs: object) -> None:
    stats = environment.stats.total
    elapsed = time.monotonic() - environment.started
    result = {
        "run_id": environment.run_id,
        "ended": datetime.now(timezone.utc).isoformat(),
        "seconds": round(elapsed, 2),
        "peak_users": environment.peak,
        "requests": stats.num_requests,
        "http_failures": stats.num_failures,
        "requests_per_second": round(stats.num_requests / elapsed, 2),
        "p95_ms": stats.get_response_time_percentile(0.95),
        "client_orders": dict(environment.counts),
    }
    prefix = environment.parsed_options.csv_prefix
    if prefix:
        Path(f"{prefix}_saga.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
    print(json.dumps(result))
