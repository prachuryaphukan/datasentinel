"""
Demo seed script – Creates sample tenants with realistic warehouse data
and intentional data quality issues for testing.

Usage:
    python -m demo.seed_warehouse
"""

import os
import sys
import sqlite3
import random
import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

WAREHOUSE_DIR = "./warehouses"


def create_warehouse(tenant_name: str) -> str:
    """Create a tenant warehouse SQLite file and return the path."""
    os.makedirs(WAREHOUSE_DIR, exist_ok=True)
    db_path = os.path.join(WAREHOUSE_DIR, f"{tenant_name}.db")

    # Remove existing DB for fresh seed
    if os.path.exists(db_path):
        os.remove(db_path)

    return db_path


def seed_acme_corp():
    """Seed warehouse for 'acme_corp' — has NULL spike in orders.customer_id."""
    db_path = create_warehouse("acme_corp")
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    # Create tables
    c.execute("""
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT,
            segment TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            amount REAL,
            status TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE payments (
            id INTEGER PRIMARY KEY,
            order_id INTEGER,
            amount REAL,
            method TEXT,
            processed_at DATETIME
        )
    """)

    # Seed customers
    segments = ["enterprise", "mid_market", "smb", "startup"]
    for i in range(1, 201):
        c.execute(
            "INSERT INTO customers (id, name, email, segment, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                i,
                f"Customer_{i}",
                f"customer{i}@example.com",
                random.choice(segments),
                (datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=random.randint(30, 365))).isoformat(),
                # INTENTIONAL: stale updated_at (48+ hours ago) for freshness detection
                (datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=random.randint(48, 120))).isoformat(),
            )
        )

    # Seed orders — with INTENTIONAL NULL spike in customer_id
    statuses = ["completed", "pending", "shipped", "cancelled"]
    for i in range(1, 1001):
        # Normal orders (first 800)
        if i <= 800:
            customer_id = random.randint(1, 200)
        else:
            # INTENTIONAL: last 200 orders have NULL customer_id (~20% NULL rate)
            customer_id = None if random.random() < 0.9 else random.randint(1, 200)

        c.execute(
            "INSERT INTO orders (id, customer_id, amount, status, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                i,
                customer_id,
                round(random.uniform(10, 500), 2),
                random.choice(statuses),
                (datetime.datetime.now(datetime.UTC) - datetime.timedelta(
                    hours=random.randint(0, 168)
                )).isoformat(),
            )
        )

    # Seed payments — with INTENTIONAL duplicates
    payment_id = 1
    for i in range(1, 801):
        amount = round(random.uniform(10, 500), 2)
        method = random.choice(["credit_card", "debit_card", "bank_transfer", "paypal"])
        processed = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(
            hours=random.randint(0, 168)
        )).isoformat()

        c.execute(
            "INSERT INTO payments (id, order_id, amount, method, processed_at) VALUES (?, ?, ?, ?, ?)",
            (payment_id, i, amount, method, processed)
        )
        payment_id += 1

        # INTENTIONAL: duplicate ~5% of payments
        if random.random() < 0.05:
            c.execute(
                "INSERT INTO payments (id, order_id, amount, method, processed_at) VALUES (?, ?, ?, ?, ?)",
                (payment_id, i, amount, method, processed)
            )
            payment_id += 1

    conn.commit()
    conn.close()
    print(f"✅ Seeded acme_corp warehouse: {db_path}")
    print("   → 200 customers, 1000 orders (~23% NULL customer_id), ~840 payments (with dupes)")


def seed_globex_inc():
    """Seed warehouse for 'globex_inc' — has distribution shift in product prices."""
    db_path = create_warehouse("globex_inc")
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT,
            price REAL,
            stock_qty INTEGER,
            last_updated DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    c.execute("""
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY,
            product_id INTEGER,
            quantity INTEGER,
            total_amount REAL,
            transaction_date DATETIME
        )
    """)

    c.execute("""
        CREATE TABLE inventory_log (
            id INTEGER PRIMARY KEY,
            product_id INTEGER,
            change_qty INTEGER,
            reason TEXT,
            logged_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Seed products — INTENTIONAL: some with extreme prices (distribution shift)
    categories = ["electronics", "clothing", "food", "home", "sports"]
    for i in range(1, 301):
        if i <= 280:
            price = round(random.uniform(5, 200), 2)
        else:
            # INTENTIONAL: price outliers (20 products with absurd prices)
            price = round(random.uniform(5000, 99999), 2)

        c.execute(
            "INSERT INTO products (id, name, category, price, stock_qty, last_updated) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                i,
                f"Product_{i}",
                random.choice(categories),
                price,
                random.randint(0, 500),
                (datetime.datetime.now(datetime.UTC) - datetime.timedelta(
                    hours=random.randint(1, 72)
                )).isoformat(),
            )
        )

    # Seed transactions
    for i in range(1, 2001):
        pid = random.randint(1, 300)
        qty = random.randint(1, 10)
        c.execute(
            "INSERT INTO transactions (id, product_id, quantity, total_amount, transaction_date) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                i,
                pid,
                qty,
                round(qty * random.uniform(5, 200), 2),
                (datetime.datetime.now(datetime.UTC) - datetime.timedelta(
                    hours=random.randint(0, 336)
                )).isoformat(),
            )
        )

    # Seed inventory log
    reasons = ["restock", "sale", "return", "damaged", "audit_adjustment"]
    for i in range(1, 501):
        c.execute(
            "INSERT INTO inventory_log (id, product_id, change_qty, reason, logged_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                i,
                random.randint(1, 300),
                random.randint(-50, 100),
                random.choice(reasons),
                (datetime.datetime.now(datetime.UTC) - datetime.timedelta(
                    hours=random.randint(0, 168)
                )).isoformat(),
            )
        )

    conn.commit()
    conn.close()
    print(f"✅ Seeded globex_inc warehouse: {db_path}")
    print("   → 300 products (20 with price outliers), 2000 transactions, 500 inventory logs")


async def register_tenants():
    """Register the seeded tenants in the DataSentinel application database."""
    from datasentinel.database import init_db, async_session
    from datasentinel.models import Tenant
    from sqlalchemy import select

    await init_db()

    async with async_session() as session:
        for name, dsn in [
            ("acme_corp", os.path.join(WAREHOUSE_DIR, "acme_corp.db")),
            ("globex_inc", os.path.join(WAREHOUSE_DIR, "globex_inc.db")),
        ]:
            existing = await session.execute(select(Tenant).where(Tenant.name == name))
            if existing.scalar():
                print(f"   Tenant '{name}' already registered")
                continue

            tenant = Tenant(name=name, warehouse_dsn=dsn)
            tenant.config = {
                "zscore_threshold": 3.0,
                "pct_change_threshold": 50.0,
            }
            session.add(tenant)
            print(f"   Registered tenant: {name}")

        await session.commit()

    print("✅ Tenants registered in DataSentinel DB")


async def run_initial_scan():
    """Run a profiling scan immediately after seeding."""
    from datasentinel.profiler.scheduler import scan_all_tenants
    print("\n🔍 Running initial profile scan...")
    await scan_all_tenants()
    print("✅ Initial scan complete")


if __name__ == "__main__":
    import asyncio

    print("🌱 DataSentinel Demo — Seeding Warehouses\n")
    print("=" * 50)

    # Seed warehouse data
    seed_acme_corp()
    seed_globex_inc()

    print("\n" + "=" * 50)
    print("📝 Registering tenants...\n")

    # Register tenants and run scan
    asyncio.run(register_tenants())
    asyncio.run(run_initial_scan())

    print("\n" + "=" * 50)
    print("🎉 Demo setup complete!")
    print("   Start the server with: python -m datasentinel.main")
    print("   Then open: http://localhost:8000")
