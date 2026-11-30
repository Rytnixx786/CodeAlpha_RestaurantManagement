# API Reference

Interactive OpenAPI documentation runs at `/api/docs/` (Swagger UI) and `/api/redoc/`.

## Authentication

Obtain a JWT token pair via `POST /api/auth/login/` and pass `Authorization: Bearer <access_token>` on protected requests.

## Error Envelope

Every error response uses a uniform JSON structure:

```json
{
  "error": {
    "code": "INSUFFICIENT_STOCK",
    "message": "Insufficient stock for one or more ingredients.",
    "details": {
      "insufficient": [
        {
          "item_id": 4,
          "item": "Black Truffle",
          "unit": "g",
          "required": "20.000",
          "available": "15.000"
        }
      ]
    }
  }
}
```

## Endpoint Summary

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health/` | Public | Service and database health check |
| `POST` | `/api/auth/register/` | Public | Register a customer account |
| `POST` | `/api/auth/login/` | Public | Obtain JWT access and refresh tokens |
| `POST` | `/api/auth/refresh/` | Public | Refresh JWT access token |
| `GET/PATCH` | `/api/auth/me/` | Authenticated | View or update current user profile |
| `GET` | `/api/categories/` | Public | List menu categories |
| `POST/PATCH/DELETE` | `/api/categories/`, `/api/categories/{id}/` | Manager+ | Create, update, or delete menu categories |
| `GET` | `/api/menu/` | Public | Browse menu items (`category`, `available`, `search`, `min_price`, `max_price`) |
| `GET` | `/api/menu/{id}/` | Public | Retrieve menu item details and recipe |
| `POST/PATCH/DELETE` | `/api/menu/`, `/api/menu/{id}/` | Manager+ | Manage menu items with nested `recipe_ingredients` |
| `GET` | `/api/inventory/` | Staff+ | List inventory items (`?low_stock=true`, `unit`, `search`) |
| `POST/PATCH/DELETE` | `/api/inventory/`, `/api/inventory/{id}/` | Manager+ | Create or update inventory item metadata |
| `POST` | `/api/inventory/{id}/restock/` | Manager+ | Add stock, log `restock` movement, resolve open alerts above reorder level |
| `POST` | `/api/inventory/{id}/adjust/` | Manager+ | Log `adjustment` or `waste` movement (blocks dropping below zero) |
| `GET` | `/api/inventory/{id}/movements/` | Manager+ | Paginated stock movement audit trail |
| `GET` | `/api/tables/` | Staff+ | List dining tables (`location`, `is_active`) |
| `POST/PATCH/DELETE` | `/api/tables/`, `/api/tables/{id}/` | Manager+ | Manage dining tables |
| `GET` | `/api/tables/availability/` | Public | Query free tables (`?datetime=&party_size=&duration=90`) |
| `POST` | `/api/reservations/` | Public / Customer | Book reservation (auto-assigns smallest fitting table if `table` omitted) |
| `GET` | `/api/reservations/` | Staff (all) / Customer (own) | List reservations (`date`, `status`, `table`) |
| `POST` | `/api/reservations/{id}/cancel/` | Owner / Staff+ | Cancel a booked reservation |
| `POST` | `/api/reservations/{id}/{seat,complete,no-show}/` | Staff+ | Transition reservation status |
| `POST` | `/api/orders/` | Authenticated | Place order with atomic stock deduction and price snapshotting |
| `GET` | `/api/orders/` | Staff+ | List orders (`status`, `date`, `table`, `order_type`) |
| `GET` | `/api/orders/{id}/` | Owner / Staff+ | Retrieve order details and line items |
| `POST` | `/api/orders/{id}/status/` | Staff+ | Advance order state (`pending -> preparing -> ready -> served -> paid`) |
| `POST` | `/api/orders/{id}/cancel/` | Staff+ | Cancel `pending` or `preparing` order and restore ingredient stock |
| `GET` | `/api/reports/daily-sales/` | Manager+ | Daily revenue, order count, average ticket, type/item/hourly breakdowns |
| `GET` | `/api/reports/sales-range/` | Manager+ | Per-day revenue and order count series (`?from=&to=`) |
| `GET` | `/api/reports/low-stock/` | Manager+ | Items at or below reorder level plus unresolved stock alerts |
| `GET` | `/api/reports/top-items/` | Manager+ | Top-selling menu items (`?days=7`) |

## Request & Response Examples

### Place an Order (`POST /api/orders/`)

Request:
```json
{
  "order_type": "dine_in",
  "table": 3,
  "items": [
    { "menu_item": 5, "quantity": 2, "notes": "Extra crispy crust" },
    { "menu_item": 14, "quantity": 2 }
  ]
}
```

Response (`201 Created`):
```json
{
  "id": 43,
  "order_number": "ORD-20261130-0043",
  "order_type": "dine_in",
  "status": "pending",
  "table": 3,
  "table_number": 3,
  "reservation": null,
  "subtotal": "43.50",
  "tax": "2.18",
  "total": "45.68",
  "notes": "",
  "created_by": 4,
  "created_by_email": "customer@codealpha.local",
  "items": [
    {
      "id": 81,
      "menu_item": 5,
      "menu_item_name": "Margherita Pizza",
      "quantity": 2,
      "unit_price": "16.50",
      "line_total": "33.00",
      "notes": "Extra crispy crust"
    },
    {
      "id": 82,
      "menu_item": 14,
      "menu_item_name": "Velvet Cappuccino",
      "quantity": 2,
      "unit_price": "5.25",
      "line_total": "10.50",
      "notes": ""
    }
  ]
}
```
