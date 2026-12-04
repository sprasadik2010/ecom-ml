import datetime
import logging
from sqlalchemy.orm import Session
from .models import User, Commission, UserRankReward, MonthlyCashback, PackageOrder
from .config import settings

logger = logging.getLogger(__name__)

# Standard Level Definitions with Royalty Schemes (Levels 1 to 10) - Revised Plan
LEVEL_CONFIG = {
    1: {
        "level": 1,
        "name": "Level 1 (Associate)",
        "target_nodes": 1,
        "target_sw": 100.0,
        "monthly_amount": 1000.0,
        "duration_months": 2,
        "target_description": "Achieve 100 SW on each side."
    },
    2: {
        "level": 2,
        "name": "Level 2 (Promoter)",
        "target_nodes": 1,
        "target_sw": 100.0,
        "monthly_amount": 2000.0,
        "duration_months": 3,
        "target_description": "At least 1 node on each side must achieve 100 SW."
    },
    3: {
        "level": 3,
        "name": "Level 3 (Team Leader)",
        "target_nodes": 4,
        "target_sw": 400.0,
        "monthly_amount": 5000.0,
        "duration_months": 3,
        "target_description": "Combine SW from any number of nodes to achieve 400 SW on each side (in multiples of 100 SW)."
    },
    4: {
        "level": 4,
        "name": "Level 4 (Senior Team Leader)",
        "target_nodes": 8,
        "target_sw": 800.0,
        "monthly_amount": 8000.0,
        "duration_months": 4,
        "target_description": "Combine SW from any number of nodes to achieve 800 SW on each side (in multiples of 100 SW)."
    },
    5: {
        "level": 5,
        "name": "Level 5 (Team Manager)",
        "target_nodes": 16,
        "target_sw": 1600.0,
        "monthly_amount": 12500.0,
        "duration_months": 4,
        "target_description": "Combine SW from any number of nodes to achieve 1,600 SW on each side."
    },
    6: {
        "level": 6,
        "name": "Level 6 (Senior Team Manager)",
        "target_nodes": 32,
        "target_sw": 3200.0,
        "monthly_amount": 20000.0,
        "duration_months": 4,
        "target_description": "Combine SW from any number of nodes to achieve 3,200 SW on each side."
    },
    7: {
        "level": 7,
        "name": "Level 7 (Area Manager)",
        "target_nodes": 64,
        "target_sw": 6400.0,
        "monthly_amount": 40000.0,
        "duration_months": 5,
        "target_description": "Combine SW from any number of nodes to achieve 6,400 SW on each side."
    },
    8: {
        "level": 8,
        "name": "Level 8 (Regional Manager)",
        "target_nodes": 128,
        "target_sw": 12800.0,
        "monthly_amount": 70000.0,
        "duration_months": 5,
        "target_description": "Combine SW from any number of nodes to achieve 12,800 SW on each side."
    },
    9: {
        "level": 9,
        "name": "Level 9 (Manager)",
        "target_nodes": 256,
        "target_sw": 25600.0,
        "monthly_amount": 100000.0,
        "duration_months": 5,
        "target_description": "Combine SW from any number of nodes to achieve 25,600 SW on each side."
    },
    10: {
        "level": 10,
        "name": "Level 10 (Senior Manager)",
        "target_nodes": 512,
        "target_sw": 51200.0,
        "monthly_amount": 100000.0,
        "duration_months": 5,
        "target_description": "Combine SW from any number of nodes to achieve 51,200 SW on each side."
    }
}



def find_binary_placement(db: Session, sponsor_id: int, position: str) -> tuple[User, str]:
    """
    Traverses the binary tree starting from the sponsor, down the specified leg (left or right),
    and returns the parent node and side where the new member should be placed (spillover).
    """
    sponsor = db.query(User).filter(User.id == sponsor_id).first()
    if not sponsor:
        raise ValueError("Sponsor not found")

    current = sponsor
    target_position = position.lower()
    if target_position not in ["left", "right"]:
        target_position = "left"

    # Extreme leg spillover search
    if target_position == "left":
        while current.left_child_id is not None:
            current = db.query(User).filter(User.id == current.left_child_id).first()
        return current, "left"
    else:
        while current.right_child_id is not None:
            current = db.query(User).filter(User.id == current.right_child_id).first()
        return current, "right"


def propagate_volume(db: Session, buyer: User, sw_amount: float):
    """
    Propagates the Sales Wallet (SW) of a purchase up the binary parent chain.
    For each ancestor, increases left_leg_sw or right_leg_sw depending on which side the buyer resides.
    """
    if sw_amount <= 0:
        return

    logger.info(f"Propagating {sw_amount} SW from buyer {buyer.username} (ID: {buyer.id})")
    
    child = buyer
    parent_id = buyer.parent_id
    
    # Traverse up the binary tree parent by parent
    while parent_id is not None:
        parent = db.query(User).filter(User.id == parent_id).first()
        if not parent:
            break
            
        # Determine if the volume comes from the left or right branch of the parent
        if child.id == parent.left_child_id:
            parent.left_leg_sw = (parent.left_leg_sw or 0.0) + sw_amount
            parent.total_left_sw = (parent.total_left_sw or 0.0) + sw_amount
            logger.info(f"Added {sw_amount} SW to Left Leg of {parent.username}. Unmatched Left SW: {parent.left_leg_sw}")
        elif child.id == parent.right_child_id:
            parent.right_leg_sw = (parent.right_leg_sw or 0.0) + sw_amount
            parent.total_right_sw = (parent.total_right_sw or 0.0) + sw_amount
            logger.info(f"Added {sw_amount} SW to Right Leg of {parent.username}. Unmatched Right SW: {parent.right_leg_sw}")
        
        db.add(parent)
        # Move one level up the tree
        child = parent
        parent_id = parent.parent_id


def award_level_promotion(db: Session, user: User, level: int):
    """
    Promotes a user to a new level and creates their monthly royalty reward schedule.
    Awards Month 1 payment immediately into their wallet.
    """
    cfg = LEVEL_CONFIG.get(level)
    if not cfg:
        return

    user.current_level = level
    user.level_name = cfg["name"]
    db.add(user)

    # Check if this user was already awarded this level to prevent duplicate rewards
    existing_reward = db.query(UserRankReward).filter(
        UserRankReward.user_id == user.id,
        UserRankReward.level == level
    ).first()

    if not existing_reward:
        now = datetime.datetime.utcnow()
        monthly_amount = cfg["monthly_amount"]
        duration_months = cfg["duration_months"]
        
        # Month 1 is disbursed immediately
        reward = UserRankReward(
            user_id=user.id,
            level=level,
            level_name=cfg["name"],
            monthly_amount=monthly_amount,
            total_months=duration_months,
            months_paid=1,
            status="completed" if duration_months <= 1 else "active",
            created_at=now,
            last_payout_at=now,
            next_payout_at=(now + datetime.timedelta(days=30)) if duration_months > 1 else None
        )
        db.add(reward)

        # Credit Month 1 payout
        user.wallet_balance = (user.wallet_balance or 0.0) + monthly_amount
        db.add(user)

        # Create Commission ledger entry
        commission = Commission(
            user_id=user.id,
            amount=monthly_amount,
            type="rank_level_reward",
            description=f"🎉 Achieved {cfg['name']}! Month 1 of {duration_months} monthly royalty (₹{monthly_amount:,.2f}) credited to wallet."
        )
        db.add(commission)
        logger.info(f"PROMOTED user {user.username} to {cfg['name']}. Month 1 royalty ₹{monthly_amount} credited.")


def get_user_qualified_nodes(db: Session, user: User) -> tuple[int, int, float, float]:
    """
    Evaluates Left subtree and Right subtree for the user:
    1. Count of nodes with personal_sw >= 100 (left_100_nodes, right_100_nodes)
    2. Combined qualifying SW in multiples of 100 SW (left_combined_sw, right_combined_sw)
    Returns (left_100_nodes, right_100_nodes, left_combined_sw, right_combined_sw).
    """
    all_users = db.query(User).filter(User.is_admin == False).all()
    user_map = {u.id: u for u in all_users}
    
    def evaluate_subtree(child_id: int | None) -> tuple[int, float]:
        if not child_id or child_id not in user_map:
            return 0, 0.0
        node_count = 0
        combined_sw = 0.0
        queue = [child_id]
        while queue:
            cid = queue.pop(0)
            u = user_map.get(cid)
            if not u:
                continue
            psw = float(u.personal_sw or 0.0)
            if psw >= 100.0:
                node_count += 1
                combined_sw += float(int(psw // 100) * 100)
            if u.left_child_id and u.left_child_id in user_map:
                queue.append(u.left_child_id)
            if u.right_child_id and u.right_child_id in user_map:
                queue.append(u.right_child_id)
        return node_count, combined_sw

    left_count, left_sw = evaluate_subtree(user.left_child_id)
    right_count, right_sw = evaluate_subtree(user.right_child_id)
    return left_count, right_count, left_sw, right_sw


def evaluate_and_award_levels(db: Session):
    """
    Evaluates rank/level qualifications across users based on Revised 10-Level Royalty Plan:
    1. Level 1 – Associate: Achieve 100 SW on each side (total_left_sw >= 100 and total_right_sw >= 100, or combined >= 100).
    2. Level 2 – Promoter: At least 1 node on each side must achieve 100 SW (left_100_nodes >= 1 and right_100_nodes >= 1).
    3. Level 3 – Team Leader: Combine SW from any number of nodes to achieve 400 SW on each side (in multiples of 100 SW).
    4. Level 4 – Senior Team Leader: Combine SW from any number of nodes to achieve 800 SW on each side (in multiples of 100 SW).
    5. Level 5 – Team Manager: Combine SW from any number of nodes to achieve 1,600 SW on each side.
    6. Level 6 – Senior Team Manager: Combine SW from any number of nodes to achieve 3,200 SW on each side.
    7. Level 7 – Area Manager: Combine SW from any number of nodes to achieve 6,400 SW on each side.
    8. Level 8 – Regional Manager: Combine SW from any number of nodes to achieve 12,800 SW on each side.
    9. Level 9 – Manager: Combine SW from any number of nodes to achieve 25,600 SW on each side.
    10. Level 10 – Senior Manager: Combine SW from any number of nodes to achieve 51,200 SW on each side.
    Note: From Level 3 onwards, SW from multiple nodes can be combined to meet the required target. Each side must independently achieve its target, in multiples of 100 SW.
    """
    users = db.query(User).filter(User.is_admin == False).all()
    user_map = {u.id: u for u in users}

    def evaluate_subtree(child_id: int | None) -> tuple[int, float]:
        if not child_id or child_id not in user_map:
            return 0, 0.0
        node_count = 0
        combined_sw = 0.0
        queue = [child_id]
        while queue:
            cid = queue.pop(0)
            u = user_map.get(cid)
            if not u:
                continue
            psw = float(u.personal_sw or 0.0)
            if psw >= 100.0:
                node_count += 1
                combined_sw += float(int(psw // 100) * 100)
            if u.left_child_id and u.left_child_id in user_map:
                queue.append(u.left_child_id)
            if u.right_child_id and u.right_child_id in user_map:
                queue.append(u.right_child_id)
        return node_count, combined_sw

    for u in users:
        curr_lvl = u.current_level or 0
        left_nodes, left_comb_sw = evaluate_subtree(u.left_child_id)
        right_nodes, right_comb_sw = evaluate_subtree(u.right_child_id)
        tot_left = float(u.total_left_sw or 0.0)
        tot_right = float(u.total_right_sw or 0.0)
        
        # Check and award all eligible levels sequentially
        for target_lvl in range(curr_lvl + 1, 11):
            target_cfg = LEVEL_CONFIG.get(target_lvl)
            if not target_cfg:
                break
            
            target_sw = float(target_cfg.get("target_sw", 100.0))
            is_qualified = False

            if target_lvl == 1:
                # Level 1 - Associate: Achieve 100 SW on each side
                is_qualified = (max(tot_left, left_comb_sw) >= 100.0 and max(tot_right, right_comb_sw) >= 100.0)
            elif target_lvl == 2:
                # Level 2 - Promoter: At least 1 node on each side must achieve 100 SW
                is_qualified = (left_nodes >= 1 and right_nodes >= 1)
            else:
                # Level 3 to 10: Combine SW from any number of nodes to achieve target_sw on each side (in multiples of 100 SW)
                is_qualified = (left_comb_sw >= target_sw and right_comb_sw >= target_sw)

            if is_qualified:
                award_level_promotion(db, u, target_lvl)
            else:
                break



def apply_franchise_cap_and_credit(user: User, raw_amount: float) -> float:
    """
    Applies the Online Franchise 200% combined re-topup cap if the user holds an active or capped Franchise.
    All income streams (Franchise ROI + Binary Matching + 5% Direct Referral) count toward the 200% limit.
    Returns the actual payable amount (trimmed if hitting 200% cap, or 0.0 if already capped).
    If user does NOT have an Online Franchise (franchise_status == 'none'), returns raw_amount unchanged.
    """
    if raw_amount <= 0:
        return 0.0
    if user.franchise_status == "capped":
        return 0.0
    if user.franchise_status == "active" and (user.franchise_cap_limit or 0.0) > 0:
        room = max(0.0, float(user.franchise_cap_limit) - float(user.franchise_earnings_total or 0.0))
        payable = round(min(raw_amount, room), 2)
        user.franchise_earnings_total = round(float(user.franchise_earnings_total or 0.0) + payable, 2)
        if user.franchise_earnings_total >= float(user.franchise_cap_limit):
            user.franchise_status = "capped"
            logger.info(f"User @{user.username} reached 200% Online Franchise Cap (₹{user.franchise_cap_limit:,.2f}). Re-topup required.")
        return payable
    return raw_amount


def check_and_award_commissions(db: Session, buyer: User, order_sw: float):
    """
    Executes the complete commission and rank progression pipeline on order checkout:
    1. Propagates leg volumes (SW) up the binary parent tree.
    2. Performs 1:1 binary leg matching:
       For each active parent, pairs Left Leg SW and Right Leg SW.
       Awards ₹10 per matching point (matched_sw * 10).
       Deducts matched volume from legs while preserving unmatched carryforward.
       Accumulates total_matched_sw.
    3. Evaluates hierarchical level/rank promotions (Level 1 to Level 6) and creates monthly royalty schedules.
    """
    db.refresh(buyer)
    
    if order_sw <= 0:
        return

    # 1. Propagate volume up the binary tree
    propagate_volume(db, buyer, order_sw)
    db.flush() # Commit intermediate volume numbers so that queries are accurate
    
    # 2. Traverse up the parent chain and perform 1:1 binary matching
    current_parent_id = buyer.parent_id
    while current_parent_id is not None:
        parent = db.query(User).filter(User.id == current_parent_id).first()
        if not parent:
            break
            
        # Matching happens on points in left leg and right leg
        unmatched_left = parent.left_leg_sw or 0.0
        unmatched_right = parent.right_leg_sw or 0.0
        matchable_sw = min(unmatched_left, unmatched_right)
        
        if matchable_sw > 0:
            if parent.status == "active":
                gross_commission = matchable_sw * 10.0
                tds_amount = gross_commission * 0.02
                sponsor_pool = gross_commission * 0.08
                net_commission = gross_commission * 0.90
                
                # Apply Online Franchise 200% combined income cap if parent holds a Franchise
                capped_net = apply_franchise_cap_and_credit(parent, net_commission)

                # Always deduct matched sales points from unmatched legs & accumulate matched SW
                parent.left_leg_sw = unmatched_left - matchable_sw
                parent.right_leg_sw = unmatched_right - matchable_sw
                parent.total_matched_sw = (parent.total_matched_sw or 0.0) + matchable_sw

                if capped_net > 0:
                    parent.wallet_balance = (parent.wallet_balance or 0.0) + capped_net
                    db.add(parent)
                    commission_record = Commission(
                        user_id=parent.id,
                        amount=capped_net,
                        type="binary_matching",
                        description=f"Team Match: {matchable_sw:g} SW paired @ ₹10 = ₹{gross_commission:,.2f} (Net ₹{capped_net:,.2f} after 10% deduction: 2% TDS + 8% 5-Level Sponsor Royalty)"
                    )
                    db.add(commission_record)
                    logger.info(f"Awarded ₹{capped_net:,.2f} net matching commission to {parent.username} (Gross: ₹{gross_commission:,.2f}, 10% cut: 2% TDS ₹{tds_amount:,.2f} + 8% Sponsor ₹{sponsor_pool:,.2f}).")
                else:
                    db.add(parent)
                    logger.info(f"Parent {parent.username} matched {matchable_sw} SW but hit 200% Franchise cap; payout capped at ₹0 until re-topup.")
                
                # Distribute 8% across up to 5 levels of upline sponsors (L1: 4% Direct, L2-L5: 1% each)
                sponsor_level = 1
                curr_sponsor_id = parent.sponsor_id
                while curr_sponsor_id is not None and sponsor_level <= 5:
                    sponsor = db.query(User).filter(User.id == curr_sponsor_id).first()
                    if not sponsor:
                        break
                    
                    if not sponsor.is_admin and sponsor.status == "active":
                        rate = 0.04 if sponsor_level == 1 else 0.01
                        rate_pct = "4%" if sponsor_level == 1 else "1%"
                        sponsor_bonus = apply_franchise_cap_and_credit(sponsor, gross_commission * rate)
                        if sponsor_bonus > 0:
                            sponsor.wallet_balance = (sponsor.wallet_balance or 0.0) + sponsor_bonus
                            db.add(sponsor)
                            
                            sponsor_comm = Commission(
                                user_id=sponsor.id,
                                amount=sponsor_bonus,
                                type="sponsor_matching_bonus",
                                description=f"Level {sponsor_level} Sponsor Match Bonus: {rate_pct} from @{parent.username}'s SW match (₹{gross_commission:,.2f}) = ₹{sponsor_bonus:,.2f}"
                            )
                            db.add(sponsor_comm)
                            logger.info(f"Awarded Level {sponsor_level} Sponsor Match Bonus ₹{sponsor_bonus:,.2f} ({rate_pct}) to sponsor {sponsor.username} from downline {parent.username}.")
                    
                    curr_sponsor_id = sponsor.sponsor_id
                    sponsor_level += 1
            else:
                logger.info(f"Parent {parent.username} has {matchable_sw} matchable SW but is INACTIVE. Volume remains unmatched.")
        else:
            logger.info(f"Parent {parent.username} unmatched legs: Left={unmatched_left}, Right={unmatched_right} (0 matched).")
            
        current_parent_id = parent.parent_id

    db.flush()

    # 3. Evaluate rank/level promotions across the organization
    evaluate_and_award_levels(db)


def process_pending_monthly_rewards(db: Session) -> dict:
    """
    Processes scheduled recurring monthly payouts for users on active level royalties.
    Disburses monthly amounts to wallet and records commission ledger entries.
    """
    now = datetime.datetime.utcnow()
    active_rewards = db.query(UserRankReward).filter(
        UserRankReward.status == "active",
        UserRankReward.next_payout_at <= now,
        UserRankReward.months_paid < UserRankReward.total_months
    ).all()
    
    processed_count = 0
    total_disbursed = 0.0
    
    for reward in active_rewards:
        user = db.query(User).filter(User.id == reward.user_id).first()
        if not user:
            continue
            
        reward.months_paid += 1
        reward.last_payout_at = now
        
        # Credit monthly reward
        user.wallet_balance = (user.wallet_balance or 0.0) + reward.monthly_amount
        db.add(user)
        
        # Commission entry
        commission = Commission(
            user_id=user.id,
            amount=reward.monthly_amount,
            type="rank_level_reward",
            description=f"{reward.level_name} Monthly Royalty - Month {reward.months_paid} of {reward.total_months} (₹{reward.monthly_amount:,.2f})"
        )
        db.add(commission)
        
        if reward.months_paid >= reward.total_months:
            reward.status = "completed"
            reward.next_payout_at = None
        else:
            reward.next_payout_at = now + datetime.timedelta(days=30)
            
        db.add(reward)
        processed_count += 1
        total_disbursed += reward.monthly_amount
        logger.info(f"Processed Month {reward.months_paid} royalty for {user.username}: ₹{reward.monthly_amount}")

    # Process scheduled monthly direct referral cashbacks & Plan B product wallet credits
    active_cashbacks = db.query(MonthlyCashback).filter(
        MonthlyCashback.status == "active",
        MonthlyCashback.next_payout_at <= now,
        MonthlyCashback.months_paid < MonthlyCashback.total_months
    ).all()

    for cb in active_cashbacks:
        user = db.query(User).filter(User.id == cb.user_id).first()
        if not user:
            continue

        cb.months_paid += 1
        cb.last_payout_at = now

        target_kind = getattr(cb, "reward_target", "cash") or "cash"
        if target_kind == "product_wallet":
            user.cash_purchase_wallet_balance = (user.cash_purchase_wallet_balance or 0.0) + cb.monthly_amount
            db.add(user)
            logger.info(f"Credited Month {cb.months_paid}/{cb.total_months} Plan B Product Cash Wallet ₹{cb.monthly_amount} for {user.username}")
        elif target_kind == "franchise_roi":
            credited_roi = apply_franchise_cap_and_credit(user, cb.monthly_amount)
            if credited_roi > 0:
                user.wallet_balance = (user.wallet_balance or 0.0) + credited_roi
                db.add(user)
                comm = Commission(
                    user_id=user.id,
                    amount=credited_roi,
                    type="franchise_monthly_roi",
                    description=f"Online Franchise Monthly Return ({cb.plan_type.upper().replace('_', ' ')}) - Month {cb.months_paid} of {cb.total_months} (₹{credited_roi:,.2f})"
                )
                db.add(comm)
                total_disbursed += credited_roi
                logger.info(f"Processed Month {cb.months_paid} Franchise ROI for {user.username}: ₹{credited_roi}")
            if user.franchise_status == "capped":
                cb.status = "completed"
                cb.next_payout_at = None
        else:
            user.wallet_balance = (user.wallet_balance or 0.0) + cb.monthly_amount
            db.add(user)

            comm = Commission(
                user_id=user.id,
                amount=cb.monthly_amount,
                type="monthly_package_cashback",
                description=f"Direct Referral Cashback ({cb.plan_type.upper().replace('_', ' ')}) - Month {cb.months_paid} of {cb.total_months} (₹{cb.monthly_amount:,.2f})"
            )
            db.add(comm)
            logger.info(f"Processed Month {cb.months_paid} cashback for {user.username}: ₹{cb.monthly_amount}")
            total_disbursed += cb.monthly_amount

        if cb.months_paid >= cb.total_months:
            cb.status = "completed"
            cb.next_payout_at = None
        else:
            cb.next_payout_at = now + datetime.timedelta(days=30)

        db.add(cb)
        processed_count += 1
        
    db.commit()
    return {
        "processed_count": processed_count,
        "total_disbursed": total_disbursed
    }


def check_and_update_direct_cashback(db: Session, sponsor: User):
    """
    Evaluates sponsor's active direct package referrals:
    - Plan A: 4 referrals -> ₹200/month for 15 months; 5 referrals -> ₹400/month for 15 months.
    - Plan B: 3 referrals -> ₹200/month for 15 months; 4 referrals -> ₹400/month for 15 months.
    """
    if not sponsor or sponsor.is_admin or sponsor.package_status not in ["active", "capped"]:
        return

    # Count active direct package referrals
    direct_referrals = db.query(User).filter(
        User.sponsor_id == sponsor.id,
        User.package_status.in_(["active", "capped"]),
        User.package_tier >= 3000.0
    ).all()
    count = len(direct_referrals)

    target_amount = 0.0
    if sponsor.package_plan == "plan_a":
        if count >= 5:
            target_amount = 400.0
        elif count >= 4:
            target_amount = 200.0
    elif sponsor.package_plan == "plan_b":
        if count >= 4:
            target_amount = 400.0
        elif count >= 3:
            target_amount = 200.0

    if target_amount <= 0.0:
        return

    # Look for existing active cashback schedule (only cash referral rewards, never product_wallet credits)
    cashback = db.query(MonthlyCashback).filter(
        MonthlyCashback.user_id == sponsor.id,
        MonthlyCashback.status == "active",
        MonthlyCashback.reward_target == "cash"
    ).first()

    now = datetime.datetime.utcnow()
    if not cashback:
        cashback = MonthlyCashback(
            user_id=sponsor.id,
            plan_type=sponsor.package_plan or "plan_a",
            monthly_amount=target_amount,
            total_months=15,
            months_paid=0,
            status="active",
            reward_target="cash",
            direct_referrals_count=count,
            created_at=now,
            next_payout_at=now + datetime.timedelta(days=30)
        )
        db.add(cashback)
        logger.info(f"Created 15-month cashback for sponsor {sponsor.username}: ₹{target_amount}/month ({count} referrals)")
    else:
        if target_amount > cashback.monthly_amount:
            cashback.monthly_amount = target_amount
            cashback.direct_referrals_count = count
            db.add(cashback)
            logger.info(f"Upgraded cashback for sponsor {sponsor.username} to ₹{target_amount}/month ({count} referrals)")


def propagate_package_volume_and_match(db: Session, joining_user: User):
    """
    Propagates 1 package node count up the binary tree and performs binary matching:
    - First pair: 2:1 or 1:2
    - Subsequent pairs: 1:1
    - Plan A: ₹300 per pair
    - Plan B: ₹400 per pair
    - Daily ceiling: ₹5,000 per day
    - Re-topup (renewal) cap: ₹9,000 (3X of ₹3,000 for Plan A) or ₹10,000 (Plan B)
    - Sponsor matching bonus: 4% to direct sponsor, 1% across 3 indirect levels (7% total)
    """
    logger.info(f"Propagating package node for user {joining_user.username} (ID: {joining_user.id})")

    child = joining_user
    parent_id = joining_user.parent_id

    while parent_id is not None:
        parent = db.query(User).filter(User.id == parent_id).first()
        if not parent:
            break

        # Increment left or right package count
        if child.id == parent.left_child_id:
            parent.package_left_count = (parent.package_left_count or 0) + 1
        elif child.id == parent.right_child_id:
            parent.package_right_count = (parent.package_right_count or 0) + 1

        db.add(parent)
        db.flush()

        # Check binary matching eligibility
        if parent.status == "active" and parent.package_status == "active" and parent.package_tier >= 3000.0:
            left_count = parent.package_left_count or 0
            right_count = parent.package_right_count or 0
            pairs_to_match = 0

            # 1. First pair matching (2:1 or 1:2)
            if not parent.package_first_pair_done:
                if left_count >= 2 and right_count >= 1:
                    parent.package_left_count -= 2
                    parent.package_right_count -= 1
                    parent.package_first_pair_done = True
                    pairs_to_match = 1
                elif left_count >= 1 and right_count >= 2:
                    parent.package_left_count -= 1
                    parent.package_right_count -= 2
                    parent.package_first_pair_done = True
                    pairs_to_match = 1
            else:
                # 2. Subsequent 1:1 matching
                pairs_to_match = min(parent.package_left_count, parent.package_right_count)
                if pairs_to_match > 0:
                    parent.package_left_count -= pairs_to_match
                    parent.package_right_count -= pairs_to_match

            if pairs_to_match > 0:
                rate_per_pair = 400.0 if parent.package_plan == "plan_b" else 300.0
                gross_commission = pairs_to_match * rate_per_pair

                # Daily ceiling check (₹5,000 / day)
                today_start = datetime.datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
                today_records = db.query(Commission).filter(
                    Commission.user_id == parent.id,
                    Commission.type == "package_binary_matching",
                    Commission.created_at >= today_start
                ).all()
                today_earned = sum(c.amount for c in today_records)
                daily_ceiling = 5000.0
                allowed_today = max(0.0, daily_ceiling - today_earned)
                gross_commission = min(gross_commission, allowed_today)

                # Re-topup cap check (₹9,000 [3X] for Plan A, ₹10,000 for Plan B)
                cap_limit = 10000.0 if parent.package_plan == "plan_b" else 9000.0
                current_earnings = parent.package_earnings_total or 0.0
                allowed_by_cap = max(0.0, cap_limit - current_earnings)
                gross_commission = min(gross_commission, allowed_by_cap)

                if gross_commission > 0:
                    tds_amount = gross_commission * 0.02
                    # 7% Sponsor matching royalty pool: 4% direct + 1% x 3 indirect
                    sponsor_pool = gross_commission * 0.07
                    net_commission = gross_commission * 0.91

                    parent.wallet_balance = (parent.wallet_balance or 0.0) + net_commission
                    parent.package_earnings_total = (parent.package_earnings_total or 0.0) + gross_commission
                    parent.package_matched_pairs = (parent.package_matched_pairs or 0) + pairs_to_match

                    if parent.package_earnings_total >= cap_limit:
                        parent.package_status = "capped"
                        logger.info(f"User {parent.username} reached package cap ₹{cap_limit:,.2f}. Status set to capped.")

                    db.add(parent)

                    comm = Commission(
                        user_id=parent.id,
                        amount=net_commission,
                        type="package_binary_matching",
                        description=f"Package Binary Match: {pairs_to_match} pair(s) @ ₹{rate_per_pair:g} = ₹{gross_commission:,.2f} (Net ₹{net_commission:,.2f} after 2% TDS & 7% Sponsor Royalty)"
                    )
                    db.add(comm)

                    # Distribute 7% Sponsor Royalty across up to 4 levels of upline sponsors
                    sponsor_level = 1
                    curr_sp_id = parent.sponsor_id
                    while curr_sp_id is not None and sponsor_level <= 4:
                        sp = db.query(User).filter(User.id == curr_sp_id).first()
                        if not sp:
                            break
                        if not sp.is_admin and sp.package_status == "active":
                            pct = 0.04 if sponsor_level == 1 else 0.01
                            pct_str = "4%" if sponsor_level == 1 else "1%"
                            sp_bonus = gross_commission * pct
                            sp_cap = 10000.0 if sp.package_plan == "plan_b" else 9000.0
                            sp_allowed = max(0.0, sp_cap - (sp.package_earnings_total or 0.0))
                            sp_bonus = min(sp_bonus, sp_allowed)

                            if sp_bonus > 0:
                                sp.wallet_balance = (sp.wallet_balance or 0.0) + sp_bonus
                                sp.package_earnings_total = (sp.package_earnings_total or 0.0) + sp_bonus
                                if sp.package_earnings_total >= sp_cap:
                                    sp.package_status = "capped"
                                db.add(sp)

                                sp_comm = Commission(
                                    user_id=sp.id,
                                    amount=sp_bonus,
                                    type="package_sponsor_bonus",
                                    description=f"Level {sponsor_level} Package Sponsor Bonus ({pct_str}) from @{parent.username}'s match: ₹{sp_bonus:,.2f}"
                                )
                                db.add(sp_comm)

                        curr_sp_id = sp.sponsor_id
                        sponsor_level += 1

        # Move up parent tree
        child = parent
        parent_id = parent.parent_id


