import math
import os
import subprocess
import time

import httpx
from dotenv import load_dotenv

load_dotenv()


def test_dashboard_queries_and_order_counts() -> None:
    """Validate the provisioned dashboard and the stored order counts it displays."""
    grafana = os.getenv("GRAFANA_URL", "http://127.0.0.1:3000")
    prom = os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090")
    auth = (os.getenv("GRAFANA_USER", "admin"), os.getenv("GRAFANA_PASSWORD", "admin"))
    with httpx.Client(timeout=15) as client:
        dashboard = (
            client.get(f"{grafana}/api/dashboards/uid/cafe-overview", auth=auth)
            .raise_for_status()
            .json()
        )
        assert dashboard["meta"]["provisioned"]
        panels = dashboard["dashboard"]["panels"]
        assert len(panels) == 4
        datasource = (
            client.get(f"{grafana}/api/datasources/uid/cafe-prometheus", auth=auth)
            .raise_for_status()
            .json()
        )
        assert datasource["type"] == "prometheus"

        expected_instances = {
            s + "-service:8000"
            for s in (
                "auth",
                "menu",
                "order",
                "inventory",
                "payment",
                "notification",
                "table",
                "reporting",
            )
        }
        sql = "SELECT status, count(*) FROM orders GROUP BY status"
        output = subprocess.check_output(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "postgres",
                "psql",
                "-XAt",
                "-U",
                os.environ["POSTGRES_USER"],
                "-d",
                "order_db",
                "-c",
                sql,
            ],
            text=True,
        )
        expected = {
            state: int(n)
            for state, n in (line.split("|") for line in output.splitlines())
        }
        deadline = time.monotonic() + 65
        while True:
            series = []
            for panel in panels:
                assert panel["datasource"]["uid"] == "cafe-prometheus"
                query = panel["targets"][0]["expr"]
                response = (
                    client.get(f"{prom}/api/v1/query", params={"query": query})
                    .raise_for_status()
                    .json()
                )
                assert response["status"] == "success"
                series.append(response["data"]["result"])
            counts = {
                item["metric"]["status"]: float(item["value"][1]) for item in series[3]
            }
            if (
                all(
                    {item["metric"]["instance"] for item in results}
                    == expected_instances
                    for results in series[:3]
                )
                and all(
                    math.isfinite(float(item["value"][1]))
                    and float(item["value"][1]) >= 0
                    for results in series[:3]
                    for item in results
                )
                and len(counts) == 9
                and all(counts.get(k) == v for k, v in expected.items())
                and sum(counts.values()) == sum(expected.values())
            ):
                break
            if time.monotonic() >= deadline:
                raise AssertionError(
                    f"Dashboard series sizes {[len(x) for x in series]}, counts {counts}, expected {expected}"
                )
            time.sleep(3)
