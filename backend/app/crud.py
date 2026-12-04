import logging
import datetime
from typing import Optional, List
from sqlalchemy.orm import Session
from .models import User, Product, Order, OrderItem, Commission, UserRankReward, PackageOrder, MonthlyCashback, SystemSetting
from .schemas import UserCreate, OrderCreate, PackageSubscribeRequest
from .auth import get_password_hash
from .mlm import (
    find_binary_placement, 
    check_and_award_commissions, 
    get_user_qualified_nodes,
    propagate_package_volume_and_match,
    check_and_update_direct_cashback,
    apply_franchise_cap_and_credit
)
from .config import settings

logger = logging.getLogger(__name__)

# --- User CRUD ---
def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    return db.query(User).filter(User.id == user_id).first()

def get_user_by_username(db: Session, username: str) -> Optional[User]:
    return db.query(User).filter(User.username == username).first()

def get_user_by_email(db: Session, email: str) -> Optional[User]:
    return db.query(User).filter(User.email == email).first()

def create_user(db: Session, user_data: UserCreate) -> User:
    # 1. Determine the sponsor and parent placement in the binary tree
    user_count = db.query(User).count()
    
    sponsor = None
    parent = None
    actual_position = None
    
    if user_count > 0:
        # Determine the sponsor (sponsor is strictly required if there are existing users)
        sponsor_username = user_data.sponsor_username
        if not sponsor_username or not sponsor_username.strip():
            raise ValueError("Referral sponsor username is required.")
            
        sponsor = None
        if sponsor_username.strip().isdigit():
            sponsor = get_user_by_id(db, int(sponsor_username.strip()))
        if not sponsor:
            sponsor = get_user_by_username(db, sponsor_username.strip())
            
        if not sponsor:
            raise ValueError(f"Referral sponsor '{sponsor_username}' does not exist.")
            
        if sponsor.is_admin:
            raise ValueError("Admin cannot sponsor users in the business tree.")
        
        # Determine binary parent using spillover logic
        parent, actual_position = find_binary_placement(db, sponsor.id, user_data.position)
        logger.info(f"Placing new user under parent {parent.username} on the {actual_position} leg.")
    else:
        # First user in system becomes the root node (no parent, no sponsor)
        logger.info("Database is empty. Registering the root user.")

    # 2. Create the user
    new_user = User(
        username=user_data.username.strip().lower(),
        email=user_data.email.strip().lower(),
        full_name=user_data.full_name.strip(),
        hashed_password=get_password_hash(user_data.password),
        phone_number=user_data.phone_number.strip() if user_data.phone_number else None,
        sponsor_id=sponsor.id if sponsor else None,
        parent_id=parent.id if parent else None,
        position=actual_position,
        status="inactive",  # Starts inactive until first purchase
    )
    db.add(new_user)
    db.flush()  # Flushes database session to get the new_user.id
    
    # 3. Update the parent's child pointer
    if parent:
        if actual_position == "left":
            parent.left_child_id = new_user.id
        else:
            parent.right_child_id = new_user.id
        db.add(parent)
        
    db.commit()
    db.refresh(new_user)
    return new_user


from sqlalchemy import or_

# --- Product CRUD ---
def get_products(db: Session, skip: int = 0, limit: int = 100, category: Optional[str] = None, search: Optional[str] = None) -> List[Product]:
    query = db.query(Product)
    if category:
        query = query.filter(Product.category == category)
    if search:
        search_pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Product.name.ilike(search_pattern),
                Product.product_code.ilike(search_pattern),
                Product.description.ilike(search_pattern)
            )
        )
    return query.offset(skip).limit(limit).all()

def get_product_by_id(db: Session, product_id: int) -> Optional[Product]:
    return db.query(Product).filter(Product.id == product_id).first()

def get_product_by_code(db: Session, product_code: str) -> Optional[Product]:
    return db.query(Product).filter(Product.product_code == product_code.strip()).first()


# --- Order CRUD ---
def create_order(db: Session, user: User, order_data: OrderCreate) -> Order:
    # Compile order items and fetch pricing/SW points from Product Catalog
    total_amount = 0.0
    total_sw = 0
    order_items = []
    
    for item in order_data.items:
        product = get_product_by_id(db, item.product_id)
        if not product:
            raise ValueError(f"Product ID {item.product_id} not found.")
        if product.stock < item.quantity:
            raise ValueError(f"Insufficient stock for product '{product.name}'. Available: {product.stock}")
            
        # Deduct inventory stock
        product.stock -= item.quantity
        db.add(product)
        
        item_price = product.price * item.quantity
        item_sw = product.sw * item.quantity
        
        total_amount += item_price
        total_sw += item_sw
        
        order_item = OrderItem(
            product_id=product.id,
            quantity=item.quantity,
            price=product.price,
            sw=product.sw,
            selected_color=item.selected_color,
            selected_size=item.selected_size
        )
        order_items.append(order_item)

    # Mutually exclusive wallet redemption (never combined in the same order):
    # 1) 'cash_wallet': Package Product Cash Wallet (100% redeemable up to available balance; excess paid via UPI)
    # 2) 'discount_wallet': Separate Discount Wallet (strictly capped at 50% of order total)
    requested_wallet = (getattr(order_data, 'wallet_type', None) or '').strip().lower()
    if not requested_wallet and getattr(order_data, 'use_purchase_wallet', False):
        requested_wallet = 'discount_wallet'

    wallet_type_used = None
    wallet_discount = 0.0

    if requested_wallet == 'cash_wallet':
        cash_bal = float(user.cash_purchase_wallet_balance or 0.0)
        if cash_bal > 0:
            wallet_discount = round(min(cash_bal, total_amount), 2)
            user.cash_purchase_wallet_balance = round(cash_bal - wallet_discount, 2)
            wallet_type_used = 'cash_wallet'
            db.add(user)
    elif requested_wallet == 'discount_wallet':
        disc_bal = float(user.purchase_wallet_balance or 0.0)
        if disc_bal > 0:
            max_discount = total_amount * 0.50
            wallet_discount = round(min(disc_bal, max_discount), 2)
            user.purchase_wallet_balance = round(disc_bal - wallet_discount, 2)
            wallet_type_used = 'discount_wallet'
            db.add(user)

    net_payable_amount = round(max(0.0, total_amount - wallet_discount), 2)

    # Create the Order
    order = Order(
        user_id=user.id,
        total_amount=total_amount,
        total_sw=total_sw,
        wallet_type_used=wallet_type_used,
        wallet_discount=wallet_discount,
        net_payable_amount=net_payable_amount,
        status="pending",
        shipping_name=order_data.shipping_name or user.full_name,
        shipping_address=order_data.shipping_address,
        shipping_city=order_data.shipping_city,
        shipping_state=order_data.shipping_state,
        shipping_zip=order_data.shipping_zip,
        shipping_phone=order_data.shipping_phone or user.phone_number,
        dispatch_status="pending",
        courier_name="Speed Post",
        items=order_items
    )
    
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def refund_order_wallet(db: Session, order: Order) -> None:
    """Restores deducted wallet balance back to the appropriate separate wallet when a pending order is cancelled."""
    refund_amt = float(order.wallet_discount or 0.0)
    if refund_amt <= 0:
        return

    buyer = db.query(User).filter(User.id == order.user_id).first()
    if not buyer:
        return

    if order.wallet_type_used == "cash_wallet":
        buyer.cash_purchase_wallet_balance = round((buyer.cash_purchase_wallet_balance or 0.0) + refund_amt, 2)
    else:
        buyer.purchase_wallet_balance = round((buyer.purchase_wallet_balance or 0.0) + refund_amt, 2)
    db.add(buyer)


def complete_checkout(db: Session, order: Order) -> Order:
    """
    Simulates payment success, marks the order as complete, updates member status (active),
    and initiates commission calculations.
    """
    if order.status == "completed":
        return order
        
    order.status = "completed"
    db.add(order)
    
    # Update buyer's personal Sales Volume (SW)
    buyer = db.query(User).filter(User.id == order.user_id).first()
    buyer.personal_sw += order.total_sw
    
    # Activate user if personal SW meets threshold
    if buyer.status == "inactive" and buyer.personal_sw >= settings.MIN_PURCHASE_FOR_ACTIVATION:
        buyer.status = "active"
        buyer.activated_at = datetime.datetime.utcnow()
        logger.info(f"User {buyer.username} has reached {buyer.personal_sw} SW and is now an ACTIVE member.")
    
    db.add(buyer)
    db.flush()
    
    # Run the commission matching and propagation pipeline
    check_and_award_commissions(db, buyer, order.total_sw)
    
    db.commit()
    db.refresh(order)
    return order


# --- Commissions CRUD ---
def get_user_commissions(db: Session, user_id: int) -> List[Commission]:
    return db.query(Commission).filter(Commission.user_id == user_id).order_by(Commission.created_at.desc()).all()


# --- Tree Genealogy ---
def get_genealogy_tree(db: Session, root_user_id: int, current_depth: int = 0, max_depth: int = 4) -> Optional[dict]:
    """
    Recursively pulls downline tree info starting from a specific node up to max_depth levels.
    """
    if current_depth > max_depth:
        return None
        
    user = get_user_by_id(db, root_user_id)
    if not user:
        return None
        
    left_100, right_100, left_sw, right_sw = get_user_qualified_nodes(db, user)
    node = {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "status": user.status,
        "position": user.position,
        "personal_sw": user.personal_sw,
        "pending_sw": user.pending_sw,
        "left_leg_sw": user.left_leg_sw,
        "right_leg_sw": user.right_leg_sw,
        "total_left_sw": user.total_left_sw,
        "total_right_sw": user.total_right_sw,
        "total_matched_sw": user.total_matched_sw or 0.0,
        "left_100_nodes": left_100,
        "right_100_nodes": right_100,
        "left_combined_sw": left_sw,
        "right_combined_sw": right_sw,
        "current_level": user.current_level or 0,
        "level_name": user.level_name or "Member",
        "left_child": None,
        "right_child": None,
        "left_child_token": user.ref_token_left if not user.left_child_id else None,
        "right_child_token": user.ref_token_right if not user.right_child_id else None
    }
    
    if user.left_child_id:
        node["left_child"] = get_genealogy_tree(db, user.left_child_id, current_depth + 1, max_depth)
    if user.right_child_id:
        node["right_child"] = get_genealogy_tree(db, user.right_child_id, current_depth + 1, max_depth)
        
    return node


# --- Rank & Monthly Reward CRUD ---
def get_user_rank_rewards(db: Session, user_id: int):
    rewards = db.query(UserRankReward).filter(UserRankReward.user_id == user_id).order_by(UserRankReward.level.desc()).all()
    user = db.query(User).filter(User.id == user_id).first()
    username = user.username if user else f"User #{user_id}"
    results = []
    for r in rewards:
        results.append({
            "id": r.id,
            "user_id": r.user_id,
            "level": r.level,
            "level_name": r.level_name,
            "monthly_amount": r.monthly_amount,
            "total_months": r.total_months,
            "months_paid": r.months_paid,
            "status": r.status,
            "created_at": r.created_at,
            "last_payout_at": r.last_payout_at,
            "next_payout_at": r.next_payout_at,
            "user_username": username
        })
    return results


def get_all_rank_rewards(db: Session):
    rewards = db.query(UserRankReward).order_by(UserRankReward.created_at.desc()).all()
    results = []
    for r in rewards:
        user = db.query(User).filter(User.id == r.user_id).first()
        results.append({
            "id": r.id,
            "user_id": r.user_id,
            "level": r.level,
            "level_name": r.level_name,
            "monthly_amount": r.monthly_amount,
            "total_months": r.total_months,
            "months_paid": r.months_paid,
            "status": r.status,
            "created_at": r.created_at,
            "last_payout_at": r.last_payout_at,
            "next_payout_at": r.next_payout_at,
            "user_username": user.username if user else f"User #{r.user_id}"
        })
    return results


# --- Package Subscription & Cashback CRUD ---
FRANCHISE_TIER_DEFAULTS = {
    "franchise_25k": 25000.0,
    "franchise_50k": 50000.0,
    "franchise_100k": 100000.0,
}


def is_franchise_plan(plan_type: str) -> bool:
    p = (plan_type or "").lower().strip()
    return p in ("franchise", "franchise_25k", "franchise_50k", "franchise_100k")


def create_package_order(db: Session, user: User, data: PackageSubscribeRequest) -> PackageOrder:
    plan = data.plan_type.lower().strip()
    tier = FRANCHISE_TIER_DEFAULTS.get(plan, data.tier_amount or 3000.0)
    pkg_order = PackageOrder(
        user_id=user.id,
        plan_type=plan,
        tier_amount=tier,
        status="pending",
        payment_method=data.payment_method or "upi_qr",
        upi_trans_id=data.upi_trans_id,
        upi_payer_vpa=data.upi_payer_vpa,
        payment_proof_url=data.payment_proof_url,
        shipping_name=data.shipping_name or user.full_name,
        shipping_address=data.shipping_address,
        shipping_city=data.shipping_city,
        shipping_state=data.shipping_state,
        shipping_zip=data.shipping_zip,
        shipping_phone=data.shipping_phone or user.phone_number,
    )
    db.add(pkg_order)
    db.commit()
    db.refresh(pkg_order)
    return pkg_order


def get_user_package_orders(db: Session, user_id: int) -> List[PackageOrder]:
    return db.query(PackageOrder).filter(PackageOrder.user_id == user_id).order_by(PackageOrder.created_at.desc()).all()


def get_all_package_orders(db: Session) -> List[PackageOrder]:
    return db.query(PackageOrder).order_by(PackageOrder.created_at.desc()).all()


def approve_package_order(db: Session, package_order_id: int, admin_notes: Optional[str] = None) -> PackageOrder:
    pkg_order = db.query(PackageOrder).filter(PackageOrder.id == package_order_id).first()
    if not pkg_order:
        raise ValueError("Package order not found.")
    if pkg_order.status == "approved":
        return pkg_order

    now = datetime.datetime.utcnow()
    pkg_order.status = "approved"
    pkg_order.approved_at = now
    if admin_notes:
        pkg_order.admin_notes = admin_notes

    user = db.query(User).filter(User.id == pkg_order.user_id).first()
    if not user:
        raise ValueError("User associated with package order not found.")

    sw_config = get_package_sw_config(db)

    # --- Branch A: Online Franchise Package Approval (₹25k, ₹50k, ₹1L) ---
    if is_franchise_plan(pkg_order.plan_type):
        if user.franchise_status == "capped":
            user.franchise_earnings_total = 0.0
        tier_amt = float(pkg_order.tier_amount or 25000.0)
        user.franchise_tier = tier_amt
        user.franchise_cap_limit = round(tier_amt * 2.0, 2) # 200% Combined Re-topup Cap
        user.franchise_status = "active"
        user.franchise_joined_at = now
        user.status = "active"
        if not user.activated_at:
            user.activated_at = now

        # Binary SW points for Franchise (Admin-configurable, default 5% value @ ₹10/SW)
        if pkg_order.plan_type == "franchise_25k":
            sw_to_credit = sw_config["franchise_25k_sw"]
        elif pkg_order.plan_type == "franchise_50k":
            sw_to_credit = sw_config["franchise_50k_sw"]
        elif pkg_order.plan_type == "franchise_100k":
            sw_to_credit = sw_config["franchise_100k_sw"]
        else:
            sw_to_credit = round(tier_amt * 0.005, 2) # 5% binary equivalent

        if sw_to_credit > 0:
            user.personal_sw = (user.personal_sw or 0.0) + sw_to_credit
            pkg_order.sw_credited = sw_to_credit

        db.add(user)
        db.add(pkg_order)
        db.flush()

        # Propagate 5% binary SW points up the tree
        if sw_to_credit > 0:
            check_and_award_commissions(db, user, sw_to_credit)

        # 5% Direct Referral Commission strictly to the 1 direct sponsor ONLY
        if user.sponsor and not user.sponsor.is_admin and user.sponsor.status == "active":
            raw_direct_bonus = round(tier_amt * 0.05, 2)
            direct_bonus = apply_franchise_cap_and_credit(user.sponsor, raw_direct_bonus)
            if direct_bonus > 0:
                user.sponsor.wallet_balance = round((user.sponsor.wallet_balance or 0.0) + direct_bonus, 2)
                db.add(user.sponsor)
                comm = Commission(
                    user_id=user.sponsor.id,
                    amount=direct_bonus,
                    type="franchise_direct_referral",
                    description=f"Online Franchise Direct Referral (5%): ₹{direct_bonus:,.2f} from @{user.username}'s ₹{tier_amt:,.0f} Franchise"
                )
                db.add(comm)
                logger.info(f"Awarded 5% Online Franchise direct referral ₹{direct_bonus:,.2f} to @{user.sponsor.username} from @{user.username}.")

        # Optional monthly Franchise ROI schedule if Admin configured > 0%
        roi_pct = float(sw_config.get("franchise_monthly_roi_pct", 0.0) or 0.0)
        roi_months = int(sw_config.get("franchise_roi_months", 12) or 12)
        if roi_pct > 0 and roi_months > 0:
            monthly_roi = round(tier_amt * (roi_pct / 100.0), 2)
            roi_schedule = MonthlyCashback(
                user_id=user.id,
                package_order_id=pkg_order.id,
                plan_type=pkg_order.plan_type,
                monthly_amount=monthly_roi,
                total_months=roi_months,
                months_paid=0,
                status="active",
                reward_target="franchise_roi",
                direct_referrals_count=0,
                created_at=now,
                next_payout_at=now + datetime.timedelta(days=30),
            )
            db.add(roi_schedule)

        db.commit()
        db.refresh(pkg_order)
        return pkg_order

    # --- Branch B: Standard Package Approval (Plan A / Plan B ₹3,000) ---
    if user.package_status == "capped":
        user.package_earnings_total = 0.0
    user.package_plan = pkg_order.plan_type
    user.package_tier = pkg_order.tier_amount
    user.package_status = "active"
    user.package_joined_at = now
    user.status = "active"
    if not user.activated_at:
        user.activated_at = now

    if pkg_order.plan_type == "plan_a":
        cash_credit = float(pkg_order.tier_amount or 3000.0)
        discount_credit = 1500.0
    else:
        cash_credit = 500.0
        discount_credit = float(pkg_order.tier_amount or 3000.0)

    user.cash_purchase_wallet_balance = round((user.cash_purchase_wallet_balance or 0.0) + cash_credit, 2)
    user.purchase_wallet_balance = round((user.purchase_wallet_balance or 0.0) + discount_credit, 2)
    pkg_order.cash_wallet_credited = cash_credit
    pkg_order.purchase_wallet_credited = discount_credit

    db.add(user)
    db.add(pkg_order)
    db.flush()

    if pkg_order.plan_type == "plan_b":
        plan_b_product_schedule = MonthlyCashback(
            user_id=user.id,
            package_order_id=pkg_order.id,
            plan_type="plan_b",
            monthly_amount=500.0,
            total_months=6,
            months_paid=1,
            status="active",
            reward_target="product_wallet",
            direct_referrals_count=0,
            created_at=now,
            last_payout_at=now,
            next_payout_at=now + datetime.timedelta(days=30),
        )
        db.add(plan_b_product_schedule)
        db.flush()

    propagate_package_volume_and_match(db, user)

    sw_to_credit = sw_config["plan_a_sw"] if pkg_order.plan_type == "plan_a" else sw_config["plan_b_sw"]
    if sw_to_credit > 0:
        user.personal_sw = (user.personal_sw or 0.0) + sw_to_credit
        pkg_order.sw_credited = sw_to_credit
        db.add(user)
        db.add(pkg_order)
        db.flush()
        check_and_award_commissions(db, user, sw_to_credit)
        logger.info(f"Distributed {sw_to_credit} SW to @{user.username} and ancestors for package #{pkg_order.id} ({pkg_order.plan_type})")

    if user.sponsor:
        check_and_update_direct_cashback(db, user.sponsor)

    db.commit()
    db.refresh(pkg_order)
    return pkg_order


def get_package_sw_config(db: Session) -> dict:
    """Fetches admin-configured SW points & Online Franchise settings."""
    def _read_float(key: str, default: float = 0.0) -> float:
        row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if not row or row.value is None:
            return default
        try:
            return max(0.0, float(row.value))
        except (ValueError, TypeError):
            return default

    return {
        "plan_a_sw": _read_float("package_plan_a_sw", 0.0),
        "plan_b_sw": _read_float("package_plan_b_sw", 0.0),
        "franchise_25k_sw": _read_float("franchise_25k_sw", 125.0),
        "franchise_50k_sw": _read_float("franchise_50k_sw", 250.0),
        "franchise_100k_sw": _read_float("franchise_100k_sw", 500.0),
        "franchise_monthly_roi_pct": _read_float("franchise_monthly_roi_pct", 0.0),
        "franchise_roi_months": int(_read_float("franchise_roi_months", 12.0)),
    }


def update_package_sw_config(
    db: Session,
    plan_a_sw: float,
    plan_b_sw: float,
    franchise_25k_sw: float = 125.0,
    franchise_50k_sw: float = 250.0,
    franchise_100k_sw: float = 500.0,
    franchise_monthly_roi_pct: float = 0.0,
    franchise_roi_months: int = 12,
) -> dict:
    """Updates admin-configured SW points & Online Franchise settings in system_settings."""
    pairs = [
        ("package_plan_a_sw", max(0.0, float(plan_a_sw)), "SW points awarded on Plan A package approval"),
        ("package_plan_b_sw", max(0.0, float(plan_b_sw)), "SW points awarded on Plan B package approval"),
        ("franchise_25k_sw", max(0.0, float(franchise_25k_sw)), "Binary SW points for ₹25,000 Online Franchise (5% value)"),
        ("franchise_50k_sw", max(0.0, float(franchise_50k_sw)), "Binary SW points for ₹50,000 Online Franchise (5% value)"),
        ("franchise_100k_sw", max(0.0, float(franchise_100k_sw)), "Binary SW points for ₹1,00,000 Online Franchise (5% value)"),
        ("franchise_monthly_roi_pct", max(0.0, float(franchise_monthly_roi_pct)), "Monthly ROI % for Online Franchise"),
        ("franchise_roi_months", int(max(1, int(franchise_roi_months))), "Duration months for Online Franchise ROI"),
    ]
    for key, val, desc in pairs:
        row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if not row:
            row = SystemSetting(key=key, value=str(val), description=desc)
        else:
            row.value = str(val)
        db.add(row)
    db.commit()
    return {
        "plan_a_sw": max(0.0, float(plan_a_sw)),
        "plan_b_sw": max(0.0, float(plan_b_sw)),
        "franchise_25k_sw": max(0.0, float(franchise_25k_sw)),
        "franchise_50k_sw": max(0.0, float(franchise_50k_sw)),
        "franchise_100k_sw": max(0.0, float(franchise_100k_sw)),
        "franchise_monthly_roi_pct": max(0.0, float(franchise_monthly_roi_pct)),
        "franchise_roi_months": int(max(1, int(franchise_roi_months))),
    }


def reject_package_order(db: Session, package_order_id: int, admin_notes: Optional[str] = None) -> PackageOrder:
    pkg_order = db.query(PackageOrder).filter(PackageOrder.id == package_order_id).first()
    if not pkg_order:
        raise ValueError("Package order not found.")
    pkg_order.status = "rejected"
    if admin_notes:
        pkg_order.admin_notes = admin_notes
    db.add(pkg_order)
    db.commit()
    db.refresh(pkg_order)
    return pkg_order


def get_user_monthly_cashbacks(db: Session, user_id: int) -> List[MonthlyCashback]:
    return db.query(MonthlyCashback).filter(MonthlyCashback.user_id == user_id).order_by(MonthlyCashback.created_at.desc()).all()


def get_all_monthly_cashbacks(db: Session) -> List[MonthlyCashback]:
    return db.query(MonthlyCashback).order_by(MonthlyCashback.created_at.desc()).all()


