"""Aggregates all API v1 routers under /api/v1."""

from fastapi import APIRouter

from app.routers import (
    admin,
    auth,
    cart,
    catalog,
    customers,
    delivery,
    gps,
    notifications,
    orders,
    payments,
    refunds,
    webhooks,
)

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(customers.router)
api_v1_router.include_router(catalog.router)
api_v1_router.include_router(cart.router)
api_v1_router.include_router(orders.router)
api_v1_router.include_router(delivery.router)
api_v1_router.include_router(gps.router)
api_v1_router.include_router(payments.router)
api_v1_router.include_router(webhooks.router)
api_v1_router.include_router(refunds.router)
api_v1_router.include_router(notifications.router)
api_v1_router.include_router(admin.router)
