"""FastAPI application entrypoint for FreshKart Supermarket."""

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.routers import api_v1_router
from app.routers.health import router as health_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("freshkart.api")

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "FreshKart Supermarket single-store backend powering Customer, Delivery Partner, "
        "Store Manager, and Super Admin portals with MySQL 8.0 and 4-role GPS RBAC."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected server error occurred.",
            "path": request.url.path,
        },
    )


@app.get("/")
def root() -> dict:
    return {
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "apps": "/apps/",
        "docs": "/docs",
        "health": "/health",
        "api_prefix": settings.API_V1_PREFIX,
    }


app.include_router(health_router)
app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@app.middleware("http")
async def pwa_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.endswith("/sw.js"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Service-Worker-Allowed"] = "/apps/"
    elif path.endswith(".json") and "manifest-" in path:
        response.headers["Content-Type"] = "application/manifest+json; charset=utf-8"
        response.headers["Cache-Control"] = "no-cache"
    return response


if FRONTEND_DIR.exists():
    app.mount("/apps", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="apps")
