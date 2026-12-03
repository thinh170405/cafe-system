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
    "Cam": ("miếng", 150, 15),
    "Sả": ("g", 500, 50),
    "Hoa nhài": ("g", 300, 30),
    "Sữa chua": ("hộp", 50, 5),
    "Bột cacao": ("g", 500, 50),
    "Muối": ("g", 500, 50),
    "Kem tươi": ("ml", 3000, 300),
    "Bánh quy socola": ("cái", 150, 15),
    "Chuối": ("g", 4000, 400),
    "Dâu tây": ("g", 4000, 400),
    "Xoài": ("g", 4000, 400),
    "Chanh dây": ("g", 3000, 300),
    "Mật ong": ("ml", 2000, 200),
    "Nước soda": ("ml", 5000, 500),
    "Việt quất": ("g", 3000, 300),
    "Lá bạc hà": ("g", 500, 50),
    "Anh đào": ("g", 2000, 200),
    "Bánh táo mini": ("phần", 50, 5),
    "Kem vani": ("viên", 100, 10),
}

RECIPES = {
    "Cà phê đen": {"Cà phê hạt": 20, "Đường": 10, "Ly": 1},
    "Cà phê sữa": {"Cà phê hạt": 20, "Sữa đặc": 30, "Ly": 1},
    "Bạc xỉu": {"Cà phê hạt": 10, "Sữa đặc": 30, "Sữa tươi": 80, "Ly": 1},
    "Cappuccino": {"Cà phê hạt": 20, "Sữa tươi": 140, "Ly": 1},
    "Cà phê đá": {"Cà phê hạt": 20, "Đường": 12, "Ly": 1},
    "Latte nóng": {"Cà phê hạt": 20, "Sữa tươi": 180, "Ly": 1},
    "Cà phê muối": {
        "Cà phê hạt": 20,
        "Sữa đặc": 25,
        "Kem tươi": 40,
        "Muối": 2,
        "Ly": 1,
    },
    "Cold brew ủ lạnh": {"Cà phê hạt": 24, "Ly": 1},
    "Espresso": {"Cà phê hạt": 18, "Ly": 1},
    "Trà đào": {"Trà": 10, "Đào": 3, "Đường": 15, "Ly": 1},
    "Trà vải": {"Trà": 10, "Vải": 3, "Đường": 15, "Ly": 1},
    "Trà đào cam sả": {"Trà": 10, "Đào": 2, "Cam": 2, "Sả": 5, "Đường": 12, "Ly": 1},
    "Trà vải hoa nhài": {"Trà": 10, "Vải": 3, "Hoa nhài": 2, "Đường": 12, "Ly": 1},
    "Sinh tố bơ": {"Bơ": 100, "Sữa đặc": 25, "Ly": 1},
    "Sinh tố bơ sữa chua": {"Bơ": 100, "Sữa chua": 1, "Sữa tươi": 80, "Ly": 1},
    "Sinh tố chuối cacao": {"Chuối": 120, "Sữa tươi": 120, "Bột cacao": 10, "Ly": 1},
    "Sinh tố dâu": {"Dâu tây": 130, "Sữa tươi": 100, "Sữa đặc": 25, "Ly": 1},
    "Sinh tố xoài": {"Xoài": 150, "Sữa tươi": 100, "Sữa đặc": 20, "Ly": 1},
    "Chocolate đá xay": {
        "Sữa tươi": 160,
        "Bột cacao": 18,
        "Bánh quy socola": 2,
        "Kem tươi": 40,
        "Ly": 1,
    },
    "Nước ép cam tươi": {"Cam": 5, "Ly": 1},
    "Soda chanh dây mật ong": {
        "Chanh dây": 80,
        "Mật ong": 20,
        "Nước soda": 180,
        "Ly": 1,
    },
    "Soda việt quất bạc hà": {
        "Việt quất": 70,
        "Lá bạc hà": 4,
        "Nước soda": 180,
        "Ly": 1,
    },
    "Cà phê socola anh đào": {
        "Cà phê hạt": 16,
        "Bột cacao": 12,
        "Anh đào": 50,
        "Sữa tươi": 100,
        "Kem tươi": 20,
        "Ly": 1,
    },
    "Bánh tiramisu": {"Bánh tiramisu": 1},
    "Bánh tiramisu cacao": {"Bánh tiramisu": 1, "Bột cacao": 8},
    "Bánh táo mini kem vani": {"Bánh táo mini": 1, "Kem vani": 1},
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
