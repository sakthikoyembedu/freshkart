"""Order checkout, transition, cancellation, and invoice DTOs."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class OrderCheckoutItem(BaseModel):
    product_id: str
    qty: int = Field(..., ge=1, le=50)
    # Optional client-claimed price — intentionally ignored server-side for security
    client_price: Decimal | None = None


class OrderCreatePayload(BaseModel):
    address_id: str | None = None
    address_override: dict | None = None
    landmark: str | None = Field(default=None, max_length=160)
    payment_method: str = Field(..., pattern="^(Razorpay|COD)$")
    consent_confirmed: bool = False
    use_cart: bool = True
    items: list[OrderCheckoutItem] | None = None


class OrderStatusTransitionPayload(BaseModel):
    status: str
    partner_id: str | None = None
    note: str | None = Field(default=None, max_length=255)
    # Mandatory COD cash gate fields when transitioning COD order -> Delivered
    cod_collected: bool = False
    tendered_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    cash_confirmed_checkbox: bool = False
    cod_handed_over: bool | None = None
    handover_note: str | None = Field(default=None, max_length=255)


class OrderCancelPayload(BaseModel):
    reason: str = Field(default="Cancelled by user", min_length=2, max_length=255)


class OrderAssignPayload(BaseModel):
    partner_id: str
    note: str | None = Field(default=None, max_length=255)


class OrderItemResponse(BaseModel):
    product_id: str | None
    product_name_snapshot: str
    unit_snapshot: str
    qty: int
    unit_price_snapshot: Decimal
    line_total: Decimal
    emoji: str


class OrderHistoryResponse(BaseModel):
    status: str
    actor_id: str | None
    actor_label: str
    note: str | None
    created_at: datetime


class OrderResponse(BaseModel):
    id: str
    customer_id: str
    customer_name: str | None = None
    partner_id: str | None
    partner_name: str | None = None
    status: str
    payment_method: str
    payment_status: str
    subtotal: Decimal
    delivery_fee: Decimal
    grand_total: Decimal
    pin: str
    address_snapshot: dict
    landmark: str | None
    consent_confirmed: bool
    cancel_reason: str | None
    cod_collected: bool
    cod_tendered: Decimal
    cod_handed_over: bool
    handover_note: str | None
    assigned_at: datetime | None
    out_for_delivery_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
    items: list[OrderItemResponse] = []
    history: list[OrderHistoryResponse] = []
