"""Cart DTOs with live price/stock revalidation alerts."""

from decimal import Decimal

from pydantic import BaseModel, Field


class CartItemAdd(BaseModel):
    product_id: str
    qty: int = Field(default=1, ge=1, le=50)


class CartItemUpdate(BaseModel):
    qty: int = Field(..., ge=0, le=50)


class CartAlert(BaseModel):
    type: str  # "price_changed" | "out_of_stock"
    product_id: str
    product_name: str
    message: str
    old_price: Decimal | None = None
    new_price: Decimal | None = None


class CartLineResponse(BaseModel):
    product_id: str
    sku: str
    name: str
    unit: str
    emoji: str
    qty: int
    snap_price: Decimal
    current_price: Decimal
    mrp: Decimal
    in_stock: bool
    price_changed: bool
    line_total: Decimal


class CartResponse(BaseModel):
    items: list[CartLineResponse]
    alerts: list[CartAlert]
    subtotal: Decimal
    delivery_fee: Decimal
    min_order_value: Decimal
    grand_total: Decimal
    meets_min_order: bool
    has_blocking_alerts: bool
