"""Payments and refunds DTOs."""

from decimal import Decimal

from pydantic import BaseModel, Field


class RazorpayOrderCreatePayload(BaseModel):
    order_id: str


class RazorpayVerifyPayload(BaseModel):
    order_id: str
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class RefundCreatePayload(BaseModel):
    order_id: str
    amount: Decimal = Field(..., gt=0)
    refund_type: str = Field(default="Full", pattern="^(Full|Partial)$")
    reason: str = Field(..., min_length=3, max_length=255)
    idempotency_key: str | None = Field(default=None, max_length=96)
