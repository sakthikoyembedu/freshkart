# FreshKart Supermarket — Local FastAPI + MySQL 8.0 Backend

Production-structured local backend powering the 4 FreshKart Supermarket portals:
- Customer App
- Delivery Partner App
- Store Manager Module
- Super Admin Module

## Prerequisites (Windows)
- Python 3.12+ (`py --version`)
- MySQL 8.0 (`Local instance MySQL80` on `127.0.0.1:3306`) & MySQL Workbench

## 1. Load Database Schema & Seed Data
In **MySQL Workbench** connected to `Local instance MySQL80`:
1. Open and execute `../sql/schema.sql` (creates `freshkart_db` + all 21 InnoDB tables).
2. Open and execute `../sql/seed.sql` (idempotent demo records with real Argon2id hashes).

*(Optional alternative after installing dependencies: run `py -m app.seed` from `backend/`.)*

## 2. Create Virtual Environment & Install Packages (PowerShell)
```powershell
cd freshkart\backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```
Edit `.env` and set `MYSQL_PASSWORD` to your local MySQL `root` password.

## 3. Run the API Server
```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Health check: `http://127.0.0.1:8000/health`
- Interactive Swagger UI: `http://127.0.0.1:8000/docs`

## 4. Run End-to-End Smoke Tests
```powershell
pytest -v tests/test_smoke.py
```

## Demo Credentials
| Role | Identifier | Credential | Notes |
| --- | --- | --- | --- |
| **Admin** | `admin@freshkart-demo.in` | `Demo@2026` | Full system access |
| **Manager** | `priya.mgr@freshkart-demo.in` | `Demo@2026` | Active (`MGR-01`) |
| **Manager** | `ramesh.mgr@freshkart-demo.in` | `Demo@2026` | Active (`MGR-02`) |
| **Manager** | `kavya.mgr@freshkart-demo.in` | `Demo@2026` | Inactive (`MGR-03`, blocked) |
| **Delivery Partner** | `+91 98402 11045` | `Partner@2026` | `DP-101` Arjun (Active, On-Duty) |
| **Delivery Partner** | `+91 98403 88412` | `Partner@2026` | `DP-102` Prakash (Active, On-Duty) |
| **Delivery Partner** | `+91 98405 33921` | `Partner@2026` | `DP-103` Dinesh (Active, Off-Duty) |
| **Delivery Partner** | `+91 98407 55102` | `Partner@2026` | `DP-104` Suresh (Deactivated, blocked) |
| **Customer (OTP)** | `+91 98410 22334` | OTP `123456` | `CUS-201` Lakshmi (with `DEV_MOCK_OTP=true`) |
| **Customer (OTP)** | `+91 98411 66778` | OTP `123456` | `CUS-202` Karthik |
| **Customer (OTP)** | `+91 98412 55441` | OTP `123456` | `CUS-203` Meenakshi |
| **Customer (OTP)** | `+91 98413 99812` | OTP `123456` | `CUS-204` Vigneshwaran |

## Regenerate Password Hashes (Optional)
```powershell
python scripts/seed_passwords.py
```
