# Entity Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ RESERVATION : "books"
    USER ||--o{ ORDER : "places"
    USER ||--o{ STOCK_MOVEMENT : "logs"
    CATEGORY ||--o{ MENU_ITEM : "groups"
    MENU_ITEM ||--o{ RECIPE_INGREDIENT : "requires"
    INVENTORY_ITEM ||--o{ RECIPE_INGREDIENT : "supplies"
    INVENTORY_ITEM ||--o{ STOCK_MOVEMENT : "tracks"
    INVENTORY_ITEM ||--o{ STOCK_ALERT : "triggers"
    TABLE ||--o{ RESERVATION : "hosts"
    TABLE ||--o{ ORDER : "serves"
    RESERVATION ||--o{ ORDER : "links"
    ORDER ||--o{ ORDER_ITEM : "contains"
    MENU_ITEM ||--o{ ORDER_ITEM : "referenced_by"
    ORDER ||--o{ STOCK_MOVEMENT : "causes"

    USER {
        bigint id PK
        string email UK
        string role "admin | manager | staff | customer"
        string first_name
        string last_name
        string phone
    }

    CATEGORY {
        bigint id PK
        string name UK
        int display_order
    }

    MENU_ITEM {
        bigint id PK
        bigint category_id FK
        string name
        text description
        decimal price "CHECK > 0"
        boolean is_active
        int prep_time_minutes "CHECK > 0"
        string image_url
    }

    INVENTORY_ITEM {
        bigint id PK
        string name UK
        string unit "g | kg | ml | l | pcs"
        decimal quantity_in_stock "CHECK >= 0"
        decimal reorder_level "CHECK >= 0"
        decimal cost_per_unit "CHECK >= 0"
    }

    RECIPE_INGREDIENT {
        bigint id PK
        bigint menu_item_id FK
        bigint inventory_item_id FK
        decimal quantity_required "CHECK > 0"
    }

    STOCK_MOVEMENT {
        bigint id PK
        bigint inventory_item_id FK
        bigint order_id FK
        bigint created_by_id FK
        decimal change
        string reason "order | order_cancel | restock | adjustment | waste"
        string note
        timestamptz created_at
    }

    STOCK_ALERT {
        bigint id PK
        bigint inventory_item_id FK
        decimal level_at_alert
        timestamptz created_at
        timestamptz resolved_at
    }

    TABLE {
        bigint id PK
        int number UK "CHECK > 0"
        int capacity "CHECK > 0"
        string location "indoor | outdoor | patio"
        boolean is_active
    }

    RESERVATION {
        bigint id PK
        bigint table_id FK
        bigint customer_id FK
        string customer_name
        string customer_phone
        int party_size "CHECK > 0"
        timestamptz reserved_for
        int duration_minutes "CHECK > 0"
        timestamptz reserved_until "CHECK > reserved_for"
        string status "booked | seated | completed | cancelled | no_show"
        text special_requests
    }

    ORDER {
        bigint id PK
        string order_number UK
        bigint table_id FK
        bigint reservation_id FK
        bigint created_by_id FK
        string order_type "dine_in | takeaway | delivery"
        string status "pending | preparing | ready | served | paid | cancelled"
        decimal subtotal "CHECK >= 0"
        decimal tax "CHECK >= 0"
        decimal total "CHECK >= 0"
        timestamptz created_at
    }

    ORDER_ITEM {
        bigint id PK
        bigint order_id FK
        bigint menu_item_id FK
        int quantity "CHECK > 0"
        decimal unit_price "CHECK > 0 (snapshot)"
        decimal line_total "CHECK > 0"
        string notes
    }
```

## Database Integrity Rules

- `inventory_qty_in_stock_gte_0`, `inventory_reorder_level_gte_0`, `inventory_cost_per_unit_gte_0`: non-negative stock, threshold, and unit cost.
- `menu_item_price_gt_0`, `menu_item_prep_time_gt_0`: positive menu item price and prep duration.
- `recipe_qty_required_gt_0` and `unique_menu_item_ingredient`: positive recipe quantities and one row per `(menu_item_id, inventory_item_id)`.
- `table_number_gt_0`, `table_capacity_gt_0`: positive table number and guest capacity.
- `reservation_party_size_gt_0`, `reservation_duration_gt_0`, `reservation_until_gt_for`: valid reservation guest counts and intervals.
- `order_subtotal_gte_0`, `order_tax_gte_0`, `order_total_gte_0`, `order_item_quantity_gt_0`, `order_item_unit_price_gt_0`, `order_item_line_total_gt_0`: valid order financials and positive line items.
