"""Catalog category and product DTOs."""

from decimal import Decimal

from pydantic import BaseModel, Field


class CategoryResponse(BaseModel):
    id: int
    name: str
    short_label: str
    emoji: str
    bg_hex: str
    sort_order: int
    is_active: bool


class ProductCreate(BaseModel):
    sku: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=160)
    category_id: int
    unit: str = Field(..., max_length=40)
    mrp: Decimal = Field(..., gt=0)
    selling_price: Decimal = Field(..., gt=0)
    in_stock: bool = True
    is_imported: bool = False
    country_of_origin: str = Field(default="India", max_length=64)
    tax_mode: str = Field(default="Inclusive (GST)", max_length=32)
    emoji: str = Field(default="📦", max_length=16)
    tint_hex: str = Field(default="#f1f5f9", max_length=12)
    image_url: str | None = Field(default=None, max_length=512)
    description: str | None = None


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category_id: int | None = None
    unit: str | None = Field(default=None, max_length=40)
    mrp: Decimal | None = Field(default=None, gt=0)
    selling_price: Decimal | None = Field(default=None, gt=0)
    in_stock: bool | None = None
    is_imported: bool | None = None
    country_of_origin: str | None = Field(default=None, max_length=64)
    tax_mode: str | None = Field(default=None, max_length=32)
    emoji: str | None = Field(default=None, max_length=16)
    tint_hex: str | None = Field(default=None, max_length=12)
    image_url: str | None = Field(default=None, max_length=512)
    description: str | None = None


class StockTogglePayload(BaseModel):
    in_stock: bool


class BulkStockItem(BaseModel):
    product_id: str
    in_stock: bool


class BulkStockPayload(BaseModel):
    items: list[BulkStockItem] = Field(..., min_length=1)


class ProductResponse(BaseModel):
    id: str
    sku: str
    name: str
    category_id: int
    category_name: str
    unit: str
    mrp: Decimal
    selling_price: Decimal
    in_stock: bool
    is_imported: bool
    country_of_origin: str
    tax_mode: str
    emoji: str
    tint_hex: str
    image_url: str | None = None
    description: str | None = None
    units_sold: int
