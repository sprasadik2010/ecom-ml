"""
Migration script to add Plan A / Plan B package columns and tables to Neon PostgreSQL.
Safe and purely additive (IF NOT EXISTS). Does not remove or alter existing data.
"""
import os
import sys
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# Load backend/.env
backend_dir = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(backend_dir, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    print("ERROR: DATABASE_URL not found in .env")
    sys.exit(1)

engine = create_engine(DATABASE_URL)

SQL_COMMANDS = [
    # 1. Add columns to users table
    """
    ALTER TABLE users 
    ADD COLUMN IF NOT EXISTS package_plan VARCHAR(50) DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS package_tier FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS package_status VARCHAR(50) DEFAULT 'none',
    ADD COLUMN IF NOT EXISTS purchase_wallet_balance FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS package_earnings_total FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS package_left_count INT DEFAULT 0,
    ADD COLUMN IF NOT EXISTS package_right_count INT DEFAULT 0,
    ADD COLUMN IF NOT EXISTS package_first_pair_done BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS package_matched_pairs INT DEFAULT 0,
    ADD COLUMN IF NOT EXISTS package_joined_at TIMESTAMP DEFAULT NULL;
    """,

    # 2. Add columns to orders table for wallet redemption
    """
    ALTER TABLE orders
    ADD COLUMN IF NOT EXISTS wallet_discount FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS net_payable_amount FLOAT DEFAULT NULL;
    """,

    # 3. Create package_orders table
    """
    CREATE TABLE IF NOT EXISTS package_orders (
        id SERIAL PRIMARY KEY,
        user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        plan_type VARCHAR(50) NOT NULL,
        tier_amount FLOAT NOT NULL DEFAULT 3000.0,
        status VARCHAR(50) NOT NULL DEFAULT 'pending',
        payment_method VARCHAR(50) DEFAULT 'upi_qr',
        upi_trans_id VARCHAR(100),
        upi_payer_vpa VARCHAR(100),
        payment_proof_url VARCHAR(500),
        purchase_wallet_credited FLOAT DEFAULT 0.0,
        shipping_name VARCHAR(150),
        shipping_address TEXT,
        shipping_city VARCHAR(100),
        shipping_state VARCHAR(100),
        shipping_zip VARCHAR(20),
        shipping_phone VARCHAR(30),
        admin_notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        approved_at TIMESTAMP DEFAULT NULL
    );
    """,

    # 4. Create monthly_cashbacks table
    """
    CREATE TABLE IF NOT EXISTS monthly_cashbacks (
        id SERIAL PRIMARY KEY,
        user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        package_order_id INT REFERENCES package_orders(id) ON DELETE SET NULL,
        plan_type VARCHAR(50) NOT NULL,
        monthly_amount FLOAT NOT NULL DEFAULT 200.0,
        total_months INT NOT NULL DEFAULT 15,
        months_paid INT NOT NULL DEFAULT 0,
        status VARCHAR(50) NOT NULL DEFAULT 'active',
        direct_referrals_count INT DEFAULT 0,
        last_payout_at TIMESTAMP DEFAULT NULL,
        next_payout_at TIMESTAMP DEFAULT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """
]

def run_migration():
    print("Connecting to database...")
    with engine.connect() as conn:
        for idx, cmd in enumerate(SQL_COMMANDS, start=1):
            print(f"Executing migration step {idx}...")
            conn.execute(text(cmd))
            conn.commit()
    print("✅ All package migration commands executed successfully!")

if __name__ == "__main__":
    run_migration()
