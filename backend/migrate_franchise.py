"""
Additive migration script to add Online Franchise columns and default system settings.
Safe and purely additive (IF NOT EXISTS / DO NOTHING). Zero database data loss.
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
    ALTER TABLE users
    ADD COLUMN IF NOT EXISTS franchise_tier FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS franchise_status VARCHAR(50) DEFAULT 'none',
    ADD COLUMN IF NOT EXISTS franchise_earnings_total FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS franchise_cap_limit FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS franchise_joined_at TIMESTAMP DEFAULT NULL;
    """,
    """
    INSERT INTO system_settings (key, value, description)
    VALUES
      ('franchise_25k_sw', '125', 'Binary SW points for ₹25,000 Online Franchise (5% value @ ₹10/SW = ₹1,250)'),
      ('franchise_50k_sw', '250', 'Binary SW points for ₹50,000 Online Franchise (5% value @ ₹10/SW = ₹2,500)'),
      ('franchise_100k_sw', '500', 'Binary SW points for ₹1,00,000 Online Franchise (5% value @ ₹10/SW = ₹5,000)'),
      ('franchise_monthly_roi_pct', '0', 'Optional monthly ROI % paid on Online Franchise (toward 200% combined cap)'),
      ('franchise_roi_months', '12', 'Duration in months for Online Franchise monthly ROI if > 0')
    ON CONFLICT (key) DO NOTHING;
    """
]

def run_migration():
    print("Connecting to Neon DB for Online Franchise additive migration...")
    with engine.connect() as conn:
        for idx, cmd in enumerate(SQL_COMMANDS, start=1):
            print(f"Executing migration step {idx}...")
            conn.execute(text(cmd))
            conn.commit()
    print("✅ Online Franchise migration completed cleanly with zero data loss!")

if __name__ == "__main__":
    run_migration()
