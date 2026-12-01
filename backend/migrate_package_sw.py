"""
Additive migration script to add sw_credited column to package_orders.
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
    """
    ALTER TABLE package_orders
    ADD COLUMN IF NOT EXISTS sw_credited FLOAT DEFAULT 0.0;
    """
]

def run_migration():
    print("Connecting to database to add sw_credited column...")
    with engine.connect() as conn:
        for idx, cmd in enumerate(SQL_COMMANDS, start=1):
            print(f"Executing step {idx}...")
            conn.execute(text(cmd))
            conn.commit()
    print("✅ package_orders.sw_credited column added with zero data loss!")

if __name__ == "__main__":
    run_migration()
