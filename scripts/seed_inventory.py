import httpx

INGREDIENTS = {
    "Cà phê hạt": ("g", 5000, 300),
    "Sữa đặc": ("ml", 4000, 250),
    "Sữa tươi": ("ml", 6000, 500),
    "Đường": ("g", 3000, 250),
    "Trà": ("g", 2000, 100),
    "Đào": ("miếng", 200, 15),
    "Vải": ("quả", 200, 15),
    "Bơ": ("g", 50, 100),
    "Ly": ("cái", 500, 50),
    "Bánh tiramisu": ("phần", 30, 5),
}

RECIPES = {
    "Cà phê đen": {"Cà phê hạt": 20, "Đường": 10, "Ly": 1},
    "Cà phê sữa": {"Cà phê hạt": 20, "Sữa đặc": 30, "Ly": 1},
    "Bạc xỉu": {"Cà phê hạt": 10, "Sữa đặc": 30, "Sữa tươi": 80, "Ly": 1},
    "Cappuccino": {"Cà phê hạt": 20, "Sữa tươi": 140, "Ly": 1},
    "Trà đào": {"Trà": 10, "Đào": 3, "Đường": 15, "Ly": 1},
    "Trà vải": {"Trà": 10, "Vải": 3, "Đường": 15, "Ly": 1},
    "Sinh tố bơ": {"Bơ": 100, "Sữa đặc": 25, "Ly": 1},
    "Bánh tiramisu": {"Bánh tiramisu": 1},
}


def seed_inventory(client: httpx.Client) -> None:
    """Create demo tables, stock and recipes without resetting existing data."""

    def request(method: str, path: str, **kwargs: object) -> httpx.Response:
        return client.request(method, path, **kwargs).raise_for_status()

    tables = {row["name"] for row in request("GET", "/tables").json()}
    for number in range(1, 11):
        name = f"Bàn {number}"
        if name not in tables:
            request(
                "POST",
                "/tables",
                json={"name": name, "zone": "A" if number <= 5 else "B"},
            )

    existing = {
        row["name"]: row["id"]
        for row in request("GET", "/inventory/ingredients").json()
    }
    for name, (unit, stock, minimum) in INGREDIENTS.items():
        if name not in existing:
            response = request(
                "POST",
                "/inventory/ingredients",
                json={
                    "name": name,
                    "unit": unit,
                    "stock_quantity": stock,
                    "min_stock": minimum,
                },
            )
            existing[name] = response.json()["id"]

    for product in request("GET", "/menu/products").json():
        code = product["name"]
        if code not in RECIPES:
            continue
        path = f"/inventory/recipes/{product['id']}"
        if not request("GET", path).json()["ingredients"]:
            request(
                "PUT",
                path,
                json={
                    "ingredients": [
                        {"ingredient_id": existing[name], "quantity": quantity}
                        for name, quantity in RECIPES[code].items()
                    ]
                },
            )
