# FreshKart Supermarket — Google Cloud Run Container
# Bundles FastAPI backend (/api/v1) + all 4 HTML portals (/apps/) in one HTTPS service.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r backend/requirements.txt

# Copy backend API and connected HTML portals
COPY backend ./backend
COPY frontend ./frontend

WORKDIR /app/backend

EXPOSE 8080

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
