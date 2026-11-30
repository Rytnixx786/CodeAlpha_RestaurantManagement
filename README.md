# CodeAlpha Restaurant Management System

[![CI](https://github.com/Rytnixx786/CodeAlpha_RestaurantManagement/actions/workflows/ci.yml/badge.svg)](https://github.com/Rytnixx786/CodeAlpha_RestaurantManagement/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Django 5.2](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)](https://www.djangoproject.com/)
[![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)

Restaurant operations REST API built with Django 5.2, Django REST Framework, and PostgreSQL. It handles menu recipes, row-locked ingredient stock deduction, table availability and reservations, kitchen order workflows, low-stock alerts, and sales reporting.

## Features

- ✅ Menu catalog with category ordering, nested recipe definitions, price/search filters, and live `is_available` calculation from ingredient stock
- ✅ Atomic order placement (`transaction.atomic()` + `select_for_update()`) that aggregates recipe quantities across lines, deducts stock, snapshots unit prices, calculates 5% tax, and rolls back in full if any ingredient is short
- ✅ Kitchen state machine (`pending -> preparing -> ready -> served -> paid`) with automatic stock restoration on cancellation from `pending` or `preparing`
- ✅ Table availability engine and reservation booking that prevents overlapping active slots, enforces opening hours and capacity, and auto-assigns the smallest fitting free table
- ⭐ Automatic `StockAlert` generation when ingredients cross `reorder_level`, resolved automatically on restock
- ⭐ Manager analytics endpoints: daily sales breakdown, date-range revenue series, top-selling items, and low-stock alert summaries (excluding cancelled orders)
- ⭐ Role-based JWT authentication (`admin`, `manager`, `staff`, `customer`), Django `Manager`/`Staff` permission groups, and Django Admin with inline recipes and order lines
- ⭐ OpenAPI 3 / Swagger UI (`/api/docs/`), multi-stage Docker Compose with PostgreSQL 17, and GitHub Actions CI

## Tech Stack

- **Backend:** Python 3.13, Django 5.2 LTS, Django REST Framework
- **Database:** PostgreSQL 17 (`psycopg` v3), SQLite fallback for local development
- **Auth & Docs:** `djangorestframework-simplejwt`, `drf-spectacular` (OpenAPI 3), `django-filter`
- **Testing & Quality:** `pytest`, `pytest-django`, `pytest-cov`, `factory-boy`, `ruff`, `pip-audit`

## Architecture & ERD

```mermaid
erDiagram
    CATEGORY ||--o{ MENU_ITEM : "groups"
    MENU_ITEM ||--o{ RECIPE_INGREDIENT : "requires"
    INVENTORY_ITEM ||--o{ RECIPE_INGREDIENT : "supplies"
    INVENTORY_ITEM ||--o{ STOCK_MOVEMENT : "tracks"
    INVENTORY_ITEM ||--o{ STOCK_ALERT : "triggers"
    TABLE ||--o{ RESERVATION : "hosts"
    TABLE ||--o{ ORDER : "serves"
    USER ||--o{ RESERVATION : "books"
    USER ||--o{ ORDER : "places"
    ORDER ||--o{ ORDER_ITEM : "contains"
    MENU_ITEM ||--o{ ORDER_ITEM : "snapshot"
```

Full column definitions and check constraints are documented in [docs/erd.md](docs/erd.md).

## Quick Start

### Option 1: Docker Compose (PostgreSQL 17 + Gunicorn)

```bash
docker compose up --build -d
docker compose exec web python manage.py seed_demo
```

Swagger UI runs at `http://localhost:8000/api/docs/` and Django Admin runs at `http://localhost:8000/admin/`.

### Option 2: Local Development

**Windows PowerShell**
```powershell
Copy-Item .env.example .env
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

**macOS / Linux (bash)**
```bash
cp .env.example .env
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### Demo Credentials (loaded by `seed_demo`)

Demo-only accounts share password `DemoPassword123!`:
- **Admin:** `admin@codealpha.local`
- **Manager:** `manager@codealpha.local`
- **Staff:** `staff@codealpha.local`
- **Customers:** `customer@codealpha.local`, `customer2@codealpha.local`

## Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` | Settings module (`dev`, `prod`, `test`) |
| `DJANGO_SECRET_KEY` | dev fallback | Secret key (`>= 50` chars required in `prod`) |
| `DEBUG` | `False` | Debug toggle |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hostnames |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | PostgreSQL or SQLite connection URL |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000,http://localhost:8000` | Allowed CORS origins |
| `TAX_RATE` | `0.05` | Sales tax rate applied to order subtotals |
| `OPEN_HOUR` | `10` | Opening hour (24h clock) for reservations |
| `CLOSE_HOUR` | `23` | Closing hour (24h clock) for reservations |

## API Reference

See [docs/api.md](docs/api.md), [postman_collection.json](postman_collection.json), and Swagger UI at `http://localhost:8000/api/docs/`.

```bash
# 1. Obtain a JWT access token as manager
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"manager@codealpha.local","password":"DemoPassword123!"}' | jq -r .access)

# 2. Browse available menu items
curl -s "http://localhost:8000/api/menu/?available=true"

# 3. Book a table for 4 guests (auto-assigns smallest fitting free table)
curl -s -X POST http://localhost:8000/api/reservations/ \
  -H "Content-Type: application/json" \
  -d '{"customer_name":"Jordan Lee","customer_phone":"+15550144","party_size":4,"reserved_for":"2027-01-15T19:00:00Z"}'

# 4. Place a dine-in order
curl -s -X POST http://localhost:8000/api/orders/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"order_type":"dine_in","table":3,"items":[{"menu_item":5,"quantity":2}]}'

# 5. View daily sales report
curl -s -H "Authorization: Bearer $TOKEN" "http://localhost:8000/api/reports/daily-sales/"
```

## Running Tests & Quality Checks

```bash
pytest --cov=apps --cov-report=term-missing --cov-fail-under=85
ruff check .
ruff format --check .
python manage.py makemigrations --check --dry-run
```

## Project Structure

```text
CodeAlpha_RestaurantManagement/
├── .github/workflows/ci.yml
├── apps/
│   ├── accounts/          # Email User model, JWT auth, role permissions & groups
│   ├── common/            # Base model, error envelope, health check, seed_demo
│   ├── inventory/         # InventoryItem, StockMovement, StockAlert, restock/adjust
│   ├── menu/              # Category, MenuItem, RecipeIngredient, live availability
│   ├── orders/            # Order, OrderItem, atomic stock deduction & state machine
│   ├── reports/           # Daily sales, sales range, top items, low-stock reports
│   └── tables/            # Table, Reservation, overlap checks & auto-assignment
├── config/
│   ├── settings/{base,dev,prod,test}.py
│   ├── urls.py
│   └── wsgi.py
├── docker/entrypoint.sh
├── docs/{api.md,erd.md}
├── tests/
├── Dockerfile
├── docker-compose.yml
├── postman_collection.json
└── README.md
```

---

Built for the **CodeAlpha Backend Development Internship** by [Rytnixx786](https://github.com/Rytnixx786). Released under the [MIT License](LICENSE).
