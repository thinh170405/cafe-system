from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.menu import OptionType

Name = Annotated[str, Field(min_length=1, max_length=160)]
Price = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class CategoryInput(BaseModel):
    name: Name
    sort_order: int = 0


class CategoryView(CategoryInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class OptionInput(BaseModel):
    type: OptionType
    name: Name
    extra_price: Price


class OptionView(OptionInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    product_id: UUID


class Availability(BaseModel):
    is_available: bool


class ProductInput(BaseModel):
    category_id: UUID
    name: Name
    description: str | None = None
    base_price: Price
    image_url: str | None = None
    is_available: bool = True
    options: list[OptionInput] = Field(default_factory=list)


class ProductView(ProductInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    options: list[OptionView]
