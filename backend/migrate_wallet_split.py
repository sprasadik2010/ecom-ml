"""
Additive migration script to split Cash Product Wallet and Discount Wallet cleanly.
Safe and purely additive (IF NOT EXISTS). Does not remove or alter existing data.
"""
import os
import sys
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

backend_dir = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(backend_dir, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    print("ERROR: DATABASE_URL not found in .env")
    sys.exit(1)

engine = create_engine(DATABASE_URL)

SQL_COMMANDS = [
    # 1. Add separate cash_purchase_wallet_balance column to users
    #    Existing purchase_wallet_balance serves as the separate Discount Wallet (50% off max)
    """
    ALTER TABLE users
    ADD COLUMN IF NOT EXISTS cash_purchase_wallet_balance FLOAT DEFAULT 0.0;
    """,

    # 2. Track which wallet type was used on an order ('cash_wallet', 'discount_wallet', or NULL)
    """
    ALTER TABLE orders
    ADD COLUMN IF NOT EXISTS wallet_type_used VARCHAR(50) DEFAULT NULL;
    """,

    # 3. Track cash_wallet_credited separately from purchase_wallet_credited (discount wallet) on package_orders
    """
    ALTER TABLE package_orders
    ADD COLUMN IF NOT EXISTS cash_wallet_credited FLOAT DEFAULT 0.0;
    """,

    # 4. Support Plan B monthly ₹500 product wallet credits alongside 15-month cashbacks
    """
    ALTER TABLE monthly_cashbacks
    ADD COLUMN IF NOT EXISTS reward_target VARCHAR(50) DEFAULT 'cash';
    """
]

def run_migration():
    print("Connecting to database for additive wallet split migration...")
    with engine.connect() as conn:
        for idx, cmd in enumerate(SQL_COMMANDS, start=1):
            print(f"Executing step {idx}...")
            conn.execute(text(cmd))
            conn.commit()
    print("✅ Additive wallet split migration completed with zero data loss!")

if __name__ == "__main__":
    run_migration()
