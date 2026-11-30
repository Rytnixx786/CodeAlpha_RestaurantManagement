from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.inventory.models import InventoryItem, StockAlert, StockMovement
from apps.menu.models import Category, MenuItem, RecipeIngredient
from apps.orders.models import Order, OrderItem
from apps.tables.models import Reservation, Table

DEMO_PASSWORD = "DemoPassword123!"


class Command(BaseCommand):
    help = "Seed idempotent demo data for the Restaurant Management System."

    @transaction.atomic
    def handle(self, *args, **options):
        users = self._seed_users()
        categories = self._seed_categories()
        inventory = self._seed_inventory()
        menu_items = self._seed_menu(categories, inventory)
        tables = self._seed_tables()
        self._seed_reservations(tables, users["customer"])
        self._seed_orders(menu_items, tables, users)

        self.stdout.write(self.style.SUCCESS("Demo data seeded."))
        self.stdout.write(
            f"Demo accounts (password: {DEMO_PASSWORD}):\n"
            "  Admin:    admin@codealpha.local\n"
            "  Manager:  manager@codealpha.local\n"
            "  Staff:    staff@codealpha.local\n"
            "  Customer: customer@codealpha.local"
        )

    def _seed_users(self) -> dict[str, User]:
        manager_group, _ = Group.objects.get_or_create(name="Manager")
        staff_group, _ = Group.objects.get_or_create(name="Staff")

        specs = [
            ("admin", "admin@codealpha.local", "Nadia", "Rahman", User.Role.ADMIN, True, True),
            (
                "manager",
                "manager@codealpha.local",
                "Tariq",
                "Hasan",
                User.Role.MANAGER,
                True,
                False,
            ),
            ("staff", "staff@codealpha.local", "Elena", "Costa", User.Role.STAFF, True, False),
            (
                "customer",
                "customer@codealpha.local",
                "Liam",
                "Brooks",
                User.Role.CUSTOMER,
                False,
                False,
            ),
            (
                "customer2",
                "customer2@codealpha.local",
                "Amina",
                "Patel",
                User.Role.CUSTOMER,
                False,
                False,
            ),
        ]
        out: dict[str, User] = {}
        for key, email, first, last, role, is_staff, is_super in specs:
            user, created = User.objects.get_or_create(
                email=email,
                defaults={
                    "first_name": first,
                    "last_name": last,
                    "phone": "+15550100",
                    "role": role,
                    "is_staff": is_staff,
                    "is_superuser": is_super,
                },
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password"])
            if role == User.Role.MANAGER:
                user.groups.add(manager_group)
            elif role == User.Role.STAFF:
                user.groups.add(staff_group)
            out[key] = user
        return out

    def _seed_categories(self) -> dict[str, Category]:
        names = [
            ("Starters", 1),
            ("Mains", 2),
            ("Desserts", 3),
            ("Beverages", 4),
        ]
        result: dict[str, Category] = {}
        for name, order in names:
            cat, _ = Category.objects.update_or_create(
                name=name,
                defaults={"display_order": order},
            )
            result[name] = cat
        return result

    def _seed_inventory(self) -> dict[str, InventoryItem]:
        # 20 ingredients; 3 intentionally at or below reorder_level
        items_spec = [
            ("Artisan Flour", "g", "25000.000", "5000.000", "0.004"),
            ("San Marzano Tomatoes", "g", "18000.000", "4000.000", "0.008"),
            ("Fresh Mozzarella", "g", "12000.000", "2500.000", "0.018"),
            ("Beef Sirloin Patty", "g", "15000.000", "3000.000", "0.024"),
            ("Brioche Bun", "pcs", "140.000", "30.000", "0.65"),
            ("Atlantic Salmon", "g", "10000.000", "2000.000", "0.032"),
            ("Chicken Breast", "g", "16000.000", "3000.000", "0.015"),
            ("Arborio Rice", "g", "14000.000", "2500.000", "0.006"),
            ("Parmigiano Reggiano", "g", "6000.000", "1200.000", "0.035"),
            ("Extra Virgin Olive Oil", "ml", "9000.000", "1500.000", "0.014"),
            ("Romaine Lettuce", "g", "7000.000", "1500.000", "0.007"),
            ("Russet Potatoes", "g", "22000.000", "5000.000", "0.003"),
            ("Dark Chocolate 70%", "g", "5000.000", "1000.000", "0.022"),
            ("Mascarpone Cheese", "g", "4500.000", "1000.000", "0.020"),
            ("Free-Range Eggs", "pcs", "180.000", "36.000", "0.35"),
            ("Espresso Beans", "g", "8000.000", "1500.000", "0.028"),
            ("Whole Milk", "ml", "20000.000", "4000.000", "0.002"),
            # Low-stock items:
            ("Fresh Basil", "g", "180.000", "250.000", "0.030"),
            ("White Truffle Oil", "ml", "90.000", "150.000", "0.095"),
            ("Ceremonial Matcha", "g", "110.000", "150.000", "0.085"),
        ]
        result: dict[str, InventoryItem] = {}
        for name, unit, stock, reorder, cost in items_spec:
            inv, _ = InventoryItem.objects.get_or_create(
                name=name,
                defaults={
                    "unit": unit,
                    "quantity_in_stock": Decimal(stock),
                    "reorder_level": Decimal(reorder),
                    "cost_per_unit": Decimal(cost),
                },
            )
            if (
                inv.is_low_stock
                and not StockAlert.objects.filter(
                    inventory_item=inv, resolved_at__isnull=True
                ).exists()
            ):
                StockAlert.objects.create(
                    inventory_item=inv,
                    level_at_alert=inv.quantity_in_stock,
                )
            result[name] = inv
        return result

    def _seed_menu(
        self,
        categories: dict[str, Category],
        inv: dict[str, InventoryItem],
    ) -> list[MenuItem]:
        menu_specs = [
            (
                "Garlic Herb Bruschetta",
                "Starters",
                "Toasted sourdough topped with marinated tomatoes, basil, and olive oil.",
                "9.50",
                10,
                [
                    ("Artisan Flour", "80.000"),
                    ("San Marzano Tomatoes", "100.000"),
                    ("Fresh Basil", "5.000"),
                ],
            ),
            (
                "Classic Caesar Salad",
                "Starters",
                "Crisp romaine tossed with shaved Parmigiano and house dressing.",
                "11.00",
                10,
                [
                    ("Romaine Lettuce", "140.000"),
                    ("Parmigiano Reggiano", "25.000"),
                    ("Extra Virgin Olive Oil", "15.000"),
                ],
            ),
            (
                "Truffle Parmesan Fries",
                "Starters",
                "Hand-cut fries finished with white truffle oil and aged Parmigiano.",
                "10.50",
                12,
                [
                    ("Russet Potatoes", "250.000"),
                    ("Parmigiano Reggiano", "20.000"),
                    ("White Truffle Oil", "4.000"),
                ],
            ),
            (
                "Roasted Tomato Veloute",
                "Starters",
                "Slow-roasted San Marzano tomato soup with basil drizzle.",
                "8.50",
                10,
                [
                    ("San Marzano Tomatoes", "220.000"),
                    ("Extra Virgin Olive Oil", "12.000"),
                    ("Fresh Basil", "4.000"),
                ],
            ),
            (
                "Margherita Pizza",
                "Mains",
                "Wood-fired pizza with San Marzano sauce, fresh mozzarella, and basil.",
                "16.50",
                18,
                [
                    ("Artisan Flour", "240.000"),
                    ("San Marzano Tomatoes", "120.000"),
                    ("Fresh Mozzarella", "130.000"),
                ],
            ),
            (
                "Signature Brioche Burger",
                "Mains",
                "Chargrilled sirloin patty on toasted brioche with hand-cut fries.",
                "18.00",
                16,
                [
                    ("Beef Sirloin Patty", "180.000"),
                    ("Brioche Bun", "1.000"),
                    ("Russet Potatoes", "180.000"),
                ],
            ),
            (
                "Pan-Seared Atlantic Salmon",
                "Mains",
                "Crispy-skin salmon served over herbed potatoes and greens.",
                "24.50",
                20,
                [
                    ("Atlantic Salmon", "200.000"),
                    ("Russet Potatoes", "160.000"),
                    ("Extra Virgin Olive Oil", "15.000"),
                ],
            ),
            (
                "Truffle Wild Risotto",
                "Mains",
                "Creamy Arborio rice finished with Parmigiano and white truffle oil.",
                "21.00",
                22,
                [
                    ("Arborio Rice", "160.000"),
                    ("Parmigiano Reggiano", "40.000"),
                    ("White Truffle Oil", "5.000"),
                ],
            ),
            (
                "Herb-Grilled Chicken",
                "Mains",
                "Free-range chicken breast marinated in olive oil and herbs.",
                "19.00",
                18,
                [
                    ("Chicken Breast", "220.000"),
                    ("Romaine Lettuce", "80.000"),
                    ("Extra Virgin Olive Oil", "15.000"),
                ],
            ),
            (
                "Quattro Formaggi Pizza",
                "Mains",
                "Artisan crust baked with mozzarella and aged Parmigiano.",
                "18.50",
                18,
                [
                    ("Artisan Flour", "240.000"),
                    ("Fresh Mozzarella", "140.000"),
                    ("Parmigiano Reggiano", "45.000"),
                ],
            ),
            (
                "Molten Chocolate Torte",
                "Desserts",
                "Warm 70% dark chocolate cake with rich ganache center.",
                "10.00",
                14,
                [
                    ("Dark Chocolate 70%", "90.000"),
                    ("Free-Range Eggs", "2.000"),
                    ("Artisan Flour", "35.000"),
                ],
            ),
            (
                "Espresso Tiramisu",
                "Desserts",
                "Whipped mascarpone layered with espresso-soaked sponge.",
                "9.50",
                10,
                [
                    ("Mascarpone Cheese", "110.000"),
                    ("Espresso Beans", "14.000"),
                    ("Free-Range Eggs", "1.000"),
                ],
            ),
            (
                "Double Espresso",
                "Beverages",
                "Freshly pulled double shot of house-roasted arabica.",
                "4.00",
                4,
                [("Espresso Beans", "18.000")],
            ),
            (
                "Velvet Cappuccino",
                "Beverages",
                "Double espresso topped with steamed whole milk microfoam.",
                "5.25",
                5,
                [("Espresso Beans", "18.000"), ("Whole Milk", "180.000")],
            ),
            (
                "Iced Ceremonial Matcha",
                "Beverages",
                "Whisked ceremonial matcha poured over chilled milk.",
                "6.00",
                5,
                [("Ceremonial Matcha", "4.000"), ("Whole Milk", "220.000")],
            ),
            (
                "Hot Artisan Cocoa",
                "Beverages",
                "Melted 70% dark chocolate whisked into steamed milk.",
                "5.50",
                6,
                [("Dark Chocolate 70%", "40.000"), ("Whole Milk", "240.000")],
            ),
        ]

        items: list[MenuItem] = []
        for name, cat_name, desc, price, prep, recipe in menu_specs:
            mi, _ = MenuItem.objects.update_or_create(
                name=name,
                category=categories[cat_name],
                defaults={
                    "description": desc,
                    "price": Decimal(price),
                    "prep_time_minutes": prep,
                    "is_active": True,
                },
            )
            for inv_name, qty in recipe:
                RecipeIngredient.objects.update_or_create(
                    menu_item=mi,
                    inventory_item=inv[inv_name],
                    defaults={"quantity_required": Decimal(qty)},
                )
            items.append(mi)
        return items

    def _seed_tables(self) -> list[Table]:
        specs = [
            (1, 2, Table.Location.INDOOR),
            (2, 2, Table.Location.INDOOR),
            (3, 4, Table.Location.INDOOR),
            (4, 4, Table.Location.INDOOR),
            (5, 4, Table.Location.PATIO),
            (6, 6, Table.Location.INDOOR),
            (7, 6, Table.Location.PATIO),
            (8, 8, Table.Location.OUTDOOR),
            (9, 8, Table.Location.OUTDOOR),
            (10, 10, Table.Location.INDOOR),
        ]
        tables: list[Table] = []
        for num, cap, loc in specs:
            t, _ = Table.objects.update_or_create(
                number=num,
                defaults={"capacity": cap, "location": loc, "is_active": True},
            )
            tables.append(t)
        return tables

    def _seed_reservations(self, tables: list[Table], customer: User) -> None:
        base_today = timezone.localtime(timezone.now()).replace(minute=0, second=0, microsecond=0)
        tomorrow = base_today + timedelta(days=1)
        slots = [
            (tables[2], tomorrow.replace(hour=13), 4, "Liam Brooks", Reservation.Status.BOOKED),
            (tables[4], tomorrow.replace(hour=18), 3, "Amina Patel", Reservation.Status.BOOKED),
            (tables[5], tomorrow.replace(hour=19), 5, "Marcus Vance", Reservation.Status.BOOKED),
            (
                tables[0],
                (tomorrow + timedelta(days=1)).replace(hour=20),
                2,
                "Clara Chen",
                Reservation.Status.BOOKED,
            ),
        ]
        for tbl, dt, size, guest_name, st in slots:
            Reservation.objects.get_or_create(
                table=tbl,
                reserved_for=dt,
                defaults={
                    "customer": customer,
                    "customer_name": guest_name,
                    "customer_phone": "+15550177",
                    "party_size": size,
                    "duration_minutes": 90,
                    "reserved_until": dt + timedelta(minutes=90),
                    "status": st,
                },
            )

    def _seed_orders(
        self,
        menu_items: list[MenuItem],
        tables: list[Table],
        users: dict[str, User],
    ) -> None:
        now = timezone.localtime(timezone.now())
        order_types = [
            Order.OrderType.DINE_IN,
            Order.OrderType.TAKEAWAY,
            Order.OrderType.DELIVERY,
        ]
        statuses = [
            Order.Status.PAID,
            Order.Status.PAID,
            Order.Status.PAID,
            Order.Status.SERVED,
            Order.Status.READY,
            Order.Status.PREPARING,
            Order.Status.CANCELLED,
        ]

        # 42 deterministic orders spread over the past 7 days (6 per day)
        for idx in range(42):
            days_ago = idx // 6
            slot_in_day = idx % 6
            order_dt = (now - timedelta(days=days_ago)).replace(
                hour=12 + slot_in_day * 2,
                minute=15,
                second=0,
                microsecond=0,
            )
            order_number = f"ORD-DEMO-{idx + 1:04d}"
            if Order.objects.filter(order_number=order_number).exists():
                continue

            otype = order_types[idx % len(order_types)]
            ostatus = (
                Order.Status.PAID
                if days_ago > 0 and statuses[idx % len(statuses)] != Order.Status.CANCELLED
                else statuses[idx % len(statuses)]
            )
            tbl = tables[idx % len(tables)] if otype == Order.OrderType.DINE_IN else None
            actor = users["staff"] if idx % 2 == 0 else users["customer"]

            m1 = menu_items[idx % len(menu_items)]
            m2 = menu_items[(idx * 3 + 5) % len(menu_items)]
            chosen = [(m1, (idx % 2) + 1)]
            if m2.id != m1.id:
                chosen.append((m2, 1))

            subtotal = Decimal("0.00")
            lines = []
            for mi, qty in chosen:
                line_total = (mi.price * Decimal(qty)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                subtotal += line_total
                lines.append((mi, qty, mi.price, line_total))

            tax = (subtotal * settings.TAX_RATE).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total = subtotal + tax

            order = Order.objects.create(
                order_number=order_number,
                table=tbl,
                order_type=otype,
                status=ostatus,
                subtotal=subtotal,
                tax=tax,
                total=total,
                created_by=actor,
            )
            Order.objects.filter(pk=order.pk).update(created_at=order_dt, updated_at=order_dt)

            OrderItem.objects.bulk_create(
                [
                    OrderItem(
                        order=order,
                        menu_item=mi,
                        quantity=qty,
                        unit_price=uprice,
                        line_total=ltotal,
                    )
                    for mi, qty, uprice, ltotal in lines
                ]
            )

            # Record historical audit movements without depleting seeded stock
            for mi, qty, _, _ in lines:
                for ri in mi.recipe_ingredients.all():
                    delta = -(ri.quantity_required * Decimal(qty))
                    mv = StockMovement.objects.create(
                        inventory_item=ri.inventory_item,
                        change=delta,
                        reason=StockMovement.Reason.ORDER,
                        order=order,
                        created_by=actor,
                        note=f"Seed {order_number}",
                    )
                    StockMovement.objects.filter(pk=mv.pk).update(created_at=order_dt)
                    if ostatus == Order.Status.CANCELLED:
                        cmv = StockMovement.objects.create(
                            inventory_item=ri.inventory_item,
                            change=-delta,
                            reason=StockMovement.Reason.ORDER_CANCEL,
                            order=order,
                            created_by=users["staff"],
                            note=f"Seed cancel {order_number}",
                        )
                        StockMovement.objects.filter(pk=cmv.pk).update(created_at=order_dt)
