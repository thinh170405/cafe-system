from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

Quantity = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=3)]
Positive = Annotated[Decimal, Field(gt=0, max_digits=16, decimal_places=3)]
Name = Annotated[str, Field(min_length=1, max_length=160)]


class IngredientData(BaseModel):
    name: Name
    unit: str = Field(min_length=1, max_length=32)
    stock_quantity: Quantity = Decimal(0)
    min_stock: Quantity = Decimal(0)


class IngredientUpdate(IngredientData):
    id: UUID


class IngredientView(IngredientData):
    id: UUID


class StockImport(BaseModel):
    quantity: Positive


class RecipeLine(BaseModel):
    ingredient_id: UUID
    quantity: Positive


class RecipeData(BaseModel):
    ingredients: list[RecipeLine] = Field(max_length=100)

    @model_validator(mode="after")
    def distinct_ingredients(self) -> "RecipeData":
        if len({line.ingredient_id for line in self.ingredients}) != len(
            self.ingredients
        ):
            raise ValueError("Ingredients must be unique")
        return self


class RecipeView(RecipeData):
    product_id: UUID


class DemandLine(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0, le=1000)


class Demand(BaseModel):
    order_id: UUID
    change_id: UUID | None = None
    items: list[DemandLine] = Field(min_length=1, max_length=50)
