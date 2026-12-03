from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, computed_field, model_validator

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
    reserved_quantity: Quantity = Decimal(0)

    @computed_field
    @property
    def available_quantity(self) -> Decimal:
        return self.stock_quantity - self.reserved_quantity


class StockImport(BaseModel):
    quantity: Positive


class StockCountData(BaseModel):
    actual_quantity: Quantity
    note: str | None = Field(default=None, max_length=500)


class StockCountView(BaseModel):
    id: UUID
    ingredient_id: UUID
    ingredient_name: str
    unit: str
    expected_quantity: Decimal
    actual_quantity: Decimal
    variance: Decimal
    note: str | None
    counted_by: UUID
    created_at: datetime


MovementKind = Literal["import", "consume", "release", "adjust"]


class MovementView(BaseModel):
    id: UUID
    ingredient_id: UUID
    ingredient_name: str
    unit: str
    type: MovementKind
    quantity: Decimal
    delta: Decimal | None
    ref: UUID | None
    created_at: datetime


class MovementHistory(BaseModel):
    items: list[MovementView]
    total_count: int
    page: int
    page_size: int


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
