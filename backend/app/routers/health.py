"""Health check endpoint verifying live MySQL connectivity."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    try:
        val = db.execute(text("SELECT 1")).scalar()
        db_ok = val == 1
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database connectivity check failed: {exc}",
        ) from exc

    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": "connected" if db_ok else "error",
        "db_name": settings.MYSQL_DB,
        "dev_mock_otp": settings.DEV_MOCK_OTP,
        "auth_mode": "phone_password",
        "razorpay_mode": "live_test" if settings.razorpay_live_configured else "local_mock",
    }
