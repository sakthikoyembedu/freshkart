"""Domain enums, state machine transitions, and shared FreshKart constants."""

from enum import Enum


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    DELIVERY_PARTNER = "DELIVERY_PARTNER"
    CUSTOMER = "CUSTOMER"


class UserStatus(str, Enum):
    ACTIVE = "Active"
    INACTIVE = "Inactive"
    DEACTIVATED = "Deactivated"
    DELETION_REQUESTED = "Deletion Requested"


class OrderStatus(str, Enum):
    PAYMENT_PENDING = "Payment Pending"
    CONFIRMED = "Confirmed"
    PACKING = "Packing"
    ASSIGNED = "Assigned"
    OUT_FOR_DELIVERY = "Out for Delivery"
    DELIVERED = "Delivered"
    CANCELLED = "Cancelled"


class PaymentMethod(str, Enum):
    RAZORPAY = "Razorpay"
    COD = "COD"


class PaymentStatus(str, Enum):
    PENDING = "Pending"
    CAPTURED = "Captured"
    CASH_PENDING = "Cash Pending"
    CASH_COLLECTED = "Cash Collected"
    REFUND_PENDING = "Refund Pending"
    REFUNDED = "Refunded"
    FAILED = "Failed"


class RefundStatus(str, Enum):
    PENDING = "Pending"
    PROCESSING = "Processing"
    COMPLETED = "Completed"
    FAILED = "Failed"


class RefundType(str, Enum):
    FULL = "Full"
    PARTIAL = "Partial"


class LocationScope(str, Enum):
    NONE = "none"
    COARSE = "coarse"
    FINE = "fine"


ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PAYMENT_PENDING: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.PACKING, OrderStatus.CANCELLED},
    OrderStatus.PACKING: {OrderStatus.ASSIGNED, OrderStatus.CANCELLED},
    OrderStatus.ASSIGNED: {
        OrderStatus.OUT_FOR_DELIVERY,
        OrderStatus.ASSIGNED,  # reassign partner
        OrderStatus.CANCELLED,  # allowed only if cutoff permits
    },
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

# Ordered stages used for cancellation cutoff evaluation
ORDER_STAGE_INDEX: dict[str, int] = {
    OrderStatus.PAYMENT_PENDING.value: 0,
    OrderStatus.CONFIRMED.value: 1,
    OrderStatus.PACKING.value: 2,
    OrderStatus.ASSIGNED.value: 3,
    OrderStatus.OUT_FOR_DELIVERY.value: 4,
    OrderStatus.DELIVERED.value: 5,
    OrderStatus.CANCELLED.value: 6,
}

ACTIVE_PARTNER_LOAD_STATUSES = (
    OrderStatus.ASSIGNED.value,
    OrderStatus.OUT_FOR_DELIVERY.value,
)

STORE_HUB_LAT = 13.0850
STORE_HUB_LNG = 80.2101
