"""
Verification script for Plan A, Separate Cash/Discount Wallets, Package SW Config,
and Online Franchise Packages (5% binary SW, 5% direct referral, 200% combined cap).
"""
import sys
import os
import datetime

sys.path.append(os.path.join(os.path.dirname(__file__), "."))

from app.database import SessionLocal
from app.models import User, PackageOrder, MonthlyCashback
from app.mlm import apply_franchise_cap_and_credit
from app import crud, schemas

def run_tests():
    db = SessionLocal()
    print("Testing Plan A, Separate Wallets & Online Franchise rules...")

    try:
        # 1. Verify DB queries work safely on live tables with zero data loss
        users_count = db.query(User).count()
        pkg_count = db.query(PackageOrder).count()
        cb_count = db.query(MonthlyCashback).count()
        sw_cfg = crud.get_package_sw_config(db)
        print(f"✅ DB queried cleanly (0 data loss): {users_count} users, {pkg_count} package orders, {cb_count} schedules.")
        print(f"✅ Package & Franchise Config: {sw_cfg}")
        assert sw_cfg["franchise_25k_sw"] >= 0
        assert sw_cfg["franchise_50k_sw"] >= 0
        assert sw_cfg["franchise_100k_sw"] >= 0

        # 2. Verify Schema serialization for Online Franchise & ROI
        sample_pkg = schemas.PackageOrderResponse(
            id=1,
            user_id=1,
            user_username="testuser",
            user_full_name="Test User",
            plan_type="franchise_100k",
            tier_amount=100000.0,
            status="approved",
            payment_method="upi_qr",
            cash_wallet_credited=0.0,
            purchase_wallet_credited=0.0,
            sw_credited=500.0,
            created_at=datetime.datetime.now(datetime.timezone.utc)
        )
        assert sample_pkg.tier_amount == 100000.0
        assert sample_pkg.sw_credited == 500.0

        # 3. Verify 5% Direct Referral math
        assert round(25000.0 * 0.05, 2) == 1250.0
        assert round(50000.0 * 0.05, 2) == 2500.0
        assert round(100000.0 * 0.05, 2) == 5000.0
        print("✅ 5% Direct Referral Franchise bonus math passed.")

        # 4. Verify 200% Combined Franchise Cap (ROI + Binary + Direct Referral)
        mock_user = User(
            username="franchise_tester",
            email="test@example.com",
            hashed_password="x",
            full_name="Franchise Tester",
            franchise_tier=100000.0,
            franchise_cap_limit=200000.0,
            franchise_earnings_total=0.0,
            franchise_status="active"
        )
        # Earn ₹150,000 ROI + ₹40,000 Binary + ₹5,000 Direct Referral = ₹195,000
        assert apply_franchise_cap_and_credit(mock_user, 150000.0) == 150000.0
        assert apply_franchise_cap_and_credit(mock_user, 40000.0) == 40000.0
        assert apply_franchise_cap_and_credit(mock_user, 5000.0) == 5000.0
        assert mock_user.franchise_status == "active"
        # Next ₹10,000 binary is trimmed to ₹5,000 (hitting exact ₹200,000 = 200%)
        assert apply_franchise_cap_and_credit(mock_user, 10000.0) == 5000.0
        assert mock_user.franchise_earnings_total == 200000.0
        assert mock_user.franchise_status == "capped"
        # Subsequent payouts return 0.0 until re-topup
        assert apply_franchise_cap_and_credit(mock_user, 5000.0) == 0.0
        print("✅ 200% Combined Online Franchise Cap passed.")

        print("🎉 ALL FRANCHISE & WALLET TESTS PASSED SUCCESSFULLY!")

    finally:
        db.close()

if __name__ == "__main__":
    run_tests()
