from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.domain import Demand, RecipeData


def test_invalid_demand_quantity() -> None:
    with pytest.raises(ValidationError):
        Demand.model_validate(
            {
                "order_id": str(uuid4()),
                "items": [{"product_id": str(uuid4()), "quantity": 0}],
            }
        )


def test_recipe_rejects_duplicate_ingredients() -> None:
    line = {"ingredient_id": str(uuid4()), "quantity": "1.25"}
    with pytest.raises(ValidationError):
        RecipeData.model_validate({"ingredients": [line, line]})
