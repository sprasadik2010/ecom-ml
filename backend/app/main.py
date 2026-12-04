import logging
import os
import re
import shutil
from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Request, BackgroundTasks
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import text
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import timedelta

from .database import get_db, engine, Base
from . import models, schemas, crud, auth, imgbb, email_utils
from .config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI App
app = FastAPI(title="Business E-commerce API", version="1.0.0")

# Setup static files directory for local image uploads
static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.on_event("startup")
def on_startup():
    logger.info("Ensuring database tables are created...")
    Base.metadata.create_all(bind=engine)
    
    # Safe SQLite/PostgreSQL migration for columns
    from sqlalchemy import text
    from .database import SessionLocal
    db = SessionLocal()
    try:
        db.execute(text("ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT FALSE"))
        db.commit()
        logger.info("Added is_admin column to users table.")
    except Exception as e:
        db.rollback()
        
    try:
        db.execute(text("ALTER TABLE users ADD COLUMN phone_number VARCHAR"))
        db.commit()
        logger.info("Added phone_number column to users table.")
    except Exception as e:
        db.rollback()

    try:
        db.execute(text("ALTER TABLE users ADD COLUMN total_matched_sw FLOAT DEFAULT 0.0"))
        db.commit()
        logger.info("Added total_matched_sw column to users table.")
    except Exception as e:
        db.rollback()

    try:
        db.execute(text("ALTER TABLE users ADD COLUMN current_level INTEGER DEFAULT 0"))
        db.commit()
        logger.info("Added current_level column to users table.")
    except Exception as e:
        db.rollback()

    try:
        db.execute(text("ALTER TABLE users ADD COLUMN level_name VARCHAR DEFAULT 'Member'"))
        db.commit()
        logger.info("Added level_name column to users table.")
    except Exception as e:
        db.rollback()

    # Migration for users table bank & payout fields
    for col, col_type in [
        ("bank_account_holder", "VARCHAR"),
        ("bank_name", "VARCHAR"),
        ("bank_account_number", "VARCHAR"),
        ("bank_ifsc", "VARCHAR"),
        ("bank_branch", "VARCHAR"),
        ("upi_id", "VARCHAR"),
        ("pan_number", "VARCHAR"),
        ("activated_at", "TIMESTAMP"),
    ]:
        try:
            db.execute(text(f"ALTER TABLE users ADD COLUMN {col} {col_type}"))
            db.commit()
            logger.info(f"Added {col} column to users table.")
        except Exception:
            db.rollback()

    try:
        db.execute(text("UPDATE users SET activated_at = created_at WHERE status = 'active' AND activated_at IS NULL"))
        db.commit()
        logger.info("Backfilled activated_at for existing active members.")
    except Exception:
        db.rollback()

    # Migration for orders table payment fields
    try:
        db.execute(text("ALTER TABLE orders ADD COLUMN payment_method VARCHAR DEFAULT 'upi_qr'"))
        db.commit()
        logger.info("Added payment_method column to orders table.")
    except Exception as e:
        db.rollback()

    try:
        db.execute(text("ALTER TABLE orders ADD COLUMN upi_trans_id VARCHAR"))
        db.commit()
        logger.info("Added upi_trans_id column to orders table.")
    except Exception as e:
        db.rollback()

    try:
        db.execute(text("ALTER TABLE orders ADD COLUMN upi_payer_vpa VARCHAR"))
        db.commit()
        logger.info("Added upi_payer_vpa column to orders table.")
    except Exception as e:
        db.rollback()

    try:
        db.execute(text("ALTER TABLE orders ADD COLUMN payment_proof_url VARCHAR"))
        db.commit()
        logger.info("Added payment_proof_url column to orders table.")
    except Exception as e:
        db.rollback()

    # Migration for orders table shipping & dispatch tracking fields
    for col, col_type in [
        ("shipping_name", "VARCHAR"),
        ("shipping_address", "VARCHAR"),
        ("shipping_city", "VARCHAR"),
        ("shipping_state", "VARCHAR"),
        ("shipping_zip", "VARCHAR"),
        ("shipping_phone", "VARCHAR"),
        ("dispatch_status", "VARCHAR DEFAULT 'pending'"),
        ("courier_name", "VARCHAR DEFAULT 'Speed Post'"),
        ("tracking_number", "VARCHAR"),
        ("tracking_url", "VARCHAR"),
        ("dispatched_at", "TIMESTAMP"),
        ("delivered_at", "TIMESTAMP"),
        ("dispatch_notes", "TEXT"),
    ]:
        try:
            db.execute(text(f"ALTER TABLE orders ADD COLUMN {col} {col_type}"))
            db.commit()
            logger.info(f"Added {col} column to orders table.")
        except Exception:
            db.rollback()

    # Migration for products table photo gallery views, product_code, and variant options
    for col, col_type in [
        ("product_code", "VARCHAR"),
        ("images", "TEXT"),
        ("colors", "TEXT"),
        ("sizes", "TEXT"),
        ("options", "TEXT"),
    ]:
        try:
            db.execute(text(f"ALTER TABLE products ADD COLUMN {col} {col_type}"))
            db.commit()
            logger.info(f"Added {col} column to products table.")
        except Exception:
            db.rollback()

    try:
        db.execute(text("UPDATE products SET product_code = 'BW-PRD-' || LPAD(id::text, 4, '0') WHERE product_code IS NULL OR product_code = ''"))
        db.commit()
    except Exception:
        db.rollback()

    # Migration for order_items table selected variant options
    for col, col_type in [
        ("selected_color", "VARCHAR"),
        ("selected_size", "VARCHAR"),
    ]:
        try:
            db.execute(text(f"ALTER TABLE order_items ADD COLUMN {col} {col_type}"))
            db.commit()
            logger.info(f"Added {col} column to order_items table.")
        except Exception:
            db.rollback()
    
    db.close()

    # Automatically ensure default admin, root user, and product catalog are seeded
    try:
        from .seed import seed_db
        seed_db()
        logger.info("Startup database seeding verified.")
    except Exception as e:
        logger.warning(f"Startup database seeding notice: {e}")


# Configure CORS
origins = [
    "http://localhost:5173",
    "http://localhost:3000",
    "http://localhost:8000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:8000",
    "https://ecom-ml-frontend.onrender.com",
    "https://ecom-ml-backend.onrender.com",
    "https://buyway.biz",
    "https://www.buyway.biz",
    "http://buyway.biz",
    "http://www.buyway.biz",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?|https://.*\.onrender\.com|https://.*\.vercel\.app|https://.*\.netlify\.app|https?://(www\.)?buyway\.biz",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled server error on {request.method} {request.url}: {exc}")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": f"Internal Server Error: {str(exc)}"},
    )

# Root endpoint
@app.get("/")
def read_root():
    return {"message": "Welcome to the Business E-commerce API!", "version": "1.0.0"}

@app.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    """
    Diagnostic endpoint to confirm database connectivity, database dialect,
    host, and table row counts in PostgreSQL.
    """
    from sqlalchemy import text
    try:
        db_type = engine.name  # 'postgresql'
        url_host = engine.url.host or "local"
        url_database = engine.url.database or "unknown"
        
        res = db.execute(text("SELECT current_database(), current_user, version();")).fetchone()
        current_db = res[0] if res else url_database
        current_user = res[1] if res else "unknown"
        pg_version = res[2].split(",")[0] if res else "unknown"
        
        product_count = db.query(models.Product).count()
        user_count = db.query(models.User).count()
        category_count = db.query(models.Category).count()
        
        return {
            "status": "connected",
            "database_type": db_type,
            "host": url_host,
            "database_name": current_db,
            "user": current_user,
            "server_version": pg_version,
            "counts": {
                "products": product_count,
                "users": user_count,
                "categories": category_count
            }
        }
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        raise HTTPException(status_code=500, detail=f"Database connection error: {str(e)}")


# --- Auth Endpoints ---

@app.get("/auth/has-users")
def has_users(db: Session = Depends(get_db)):
    count = db.query(models.User).filter(models.User.is_admin == False).count()
    return {"has_users": count > 0}


def decrypt_referral(token: str) -> tuple[str, str]:
    import hashlib
    import base64
    from cryptography.fernet import Fernet
    key_bytes = hashlib.sha256(settings.SECRET_KEY.encode('utf-8')).digest()
    fernet_key = base64.urlsafe_b64encode(key_bytes)
    f = Fernet(fernet_key)
    try:
        decrypted = f.decrypt(token.encode('utf-8')).decode('utf-8')
        sponsor, position = decrypted.split(":")
        if position not in ["left", "right"]:
            raise ValueError("Invalid placement position in token.")
        return sponsor, position
    except Exception:
        raise ValueError("Invalid or tampered referral token.")


@app.get("/auth/verify-referral")
def verify_referral(token: str, db: Session = Depends(get_db)):
    try:
        sponsor_identifier, position = decrypt_referral(token)
        # Support permanent ID-based referral links and legacy username-based links
        if sponsor_identifier.isdigit():
            sponsor = crud.get_user_by_id(db, int(sponsor_identifier))
        else:
            sponsor = crud.get_user_by_username(db, sponsor_identifier)

        if not sponsor:
            raise HTTPException(status_code=400, detail="Referral sponsor account does not exist.")
        if sponsor.is_admin:
            raise HTTPException(status_code=400, detail="Admin cannot sponsor tree nodes.")
        return {"sponsor": sponsor.username, "position": position}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/auth/register", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    # Validate username formatting
    clean_username = user_data.username.strip().lower()
    if ' ' in clean_username:
        raise HTTPException(status_code=400, detail="Username cannot contain spaces.")
    if len(clean_username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters long.")
    if not re.match(r'^[a-z0-9_]+$', clean_username):
        raise HTTPException(status_code=400, detail="Username can only contain alphanumeric characters and underscores.")

    # Validate password formatting
    if ' ' in user_data.password:
        raise HTTPException(status_code=400, detail="Password cannot contain spaces.")
    if len(user_data.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters long.")

    # Check if username or email already exists
    db_user = crud.get_user_by_username(db, clean_username)
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered.")
        
    db_email = crud.get_user_by_email(db, user_data.email.strip().lower())
    if db_email:
        raise HTTPException(status_code=400, detail="Email already registered.")
        
    # Check token validation if there are existing non-admin users in the system
    user_count = db.query(models.User).filter(models.User.is_admin == False).count()
    if user_count > 0:
        if not user_data.token:
            raise HTTPException(status_code=400, detail="Referral token is required for registration.")
        
        try:
            sponsor_identifier, position = decrypt_referral(user_data.token)
            if sponsor_identifier.isdigit():
                sponsor_user = crud.get_user_by_id(db, int(sponsor_identifier))
                if not sponsor_user:
                    raise HTTPException(status_code=400, detail="Referral sponsor account does not exist.")
                user_data.sponsor_username = sponsor_user.username
            else:
                user_data.sponsor_username = sponsor_identifier
            user_data.position = position
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        
    try:
        new_user = crud.create_user(db, user_data)
        return new_user
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error during registration: {e}")
        raise HTTPException(status_code=500, detail="Internal server error during registration.")


@app.post("/auth/login", response_model=schemas.Token)
def login_user(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = crud.get_user_by_username(db, form_data.username)
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = auth.create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


# --- Password Reset Endpoints ---

@app.post("/auth/forgot-password", response_model=schemas.MessageResponse)
def forgot_password(
    request_data: schemas.ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Accepts an email address and dispatches a password reset link.
    Returns a uniform message regardless of email existence to prevent user enumeration.
    """
    email = request_data.email.strip().lower()
    user = crud.get_user_by_email(db, email)
    if user:
        token = auth.create_password_reset_token(user.email)
        background_tasks.add_task(
            email_utils.send_password_reset_email,
            to_email=user.email,
            recipient_name=user.full_name or user.username,
            reset_token=token
        )
    return {
        "message": "If an account exists with this email address, a password reset link has been sent. Please check your inbox and spam folder."
    }


@app.get("/auth/verify-reset-token", response_model=schemas.VerifyResetTokenResponse)
def verify_reset_token(token: str, db: Session = Depends(get_db)):
    """
    Validates a password reset token from the email link.
    """
    email = auth.verify_password_reset_token(token)
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The password reset link is invalid or has expired. Please request a new one."
        )
    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account associated with this reset link was not found."
        )
    return {"valid": True, "email": user.email, "username": user.username}


@app.post("/auth/reset-password", response_model=schemas.MessageResponse)
def reset_password(req: schemas.ResetPasswordRequest, db: Session = Depends(get_db)):
    """
    Resets the user's password given a valid reset token.
    """
    email = auth.verify_password_reset_token(req.token)
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The password reset link is invalid or has expired. Please request a new one."
        )
    user = crud.get_user_by_email(db, email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account associated with this reset link was not found."
        )

    # Hash and update the new password
    user.hashed_password = auth.get_password_hash(req.new_password)
    db.add(user)
    db.commit()
    logger.info(f"Password successfully reset for user @{user.username} ({user.email})")

    return {
        "message": "Your password has been successfully reset! You can now log in with your new password."
    }


# --- User Endpoints ---

@app.get("/users/me", response_model=schemas.UserResponse)
def get_current_user_profile(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    user = crud.get_user_by_id(db, current_user.id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return user


@app.put("/users/me/profile", response_model=schemas.UserResponse)
def update_current_user_profile(
    profile_data: schemas.UserProfileUpdate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    user = crud.get_user_by_id(db, current_user.id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    is_admin = bool(user.is_admin)

    # 1. Full Name lock rule: If regular user already has full_name set, prevent alteration
    if profile_data.full_name is not None:
        clean_name = profile_data.full_name.strip()
        if clean_name:
            if not is_admin and user.full_name and user.full_name.strip() and user.full_name.strip().lower() != clean_name.lower():
                raise HTTPException(
                    status_code=400,
                    detail="Full Name is locked once registered. Please contact Admin to change your name."
                )
            user.full_name = clean_name

    # 2. Phone Number lock rule: If regular user already has phone_number set, prevent alteration
    if profile_data.phone_number is not None:
        clean_phone = profile_data.phone_number.strip()
        if clean_phone:
            if not is_admin and user.phone_number and user.phone_number.strip() and user.phone_number.strip() != clean_phone:
                raise HTTPException(
                    status_code=400,
                    detail="Phone Number is locked once registered. Please contact Admin to change your mobile number."
                )
            user.phone_number = clean_phone

    # 3. Bank Account details lock rule: If regular user already has bank account set, prevent changes
    has_existing_bank = bool(user.bank_account_number and user.bank_account_number.strip())
    if not is_admin and has_existing_bank:
        if profile_data.bank_account_number and profile_data.bank_account_number.strip() != (user.bank_account_number or '').strip():
            raise HTTPException(
                status_code=400,
                detail="Bank Account details are locked once saved. Please contact Admin to request changes."
            )
        if profile_data.bank_ifsc and profile_data.bank_ifsc.strip().upper() != (user.bank_ifsc or '').strip().upper():
            raise HTTPException(
                status_code=400,
                detail="Bank Account details are locked once saved. Please contact Admin to request changes."
            )
    else:
        # User is either Admin or setting bank details for the first time
        if profile_data.bank_account_holder is not None:
            user.bank_account_holder = profile_data.bank_account_holder.strip()
        if profile_data.bank_name is not None:
            user.bank_name = profile_data.bank_name.strip()
        if profile_data.bank_account_number is not None:
            user.bank_account_number = profile_data.bank_account_number.strip()
        if profile_data.bank_ifsc is not None:
            user.bank_ifsc = profile_data.bank_ifsc.strip().upper()
        if profile_data.bank_branch is not None:
            user.bank_branch = profile_data.bank_branch.strip()
        if profile_data.upi_id is not None:
            user.upi_id = profile_data.upi_id.strip().lower()
        if profile_data.pan_number is not None:
            user.pan_number = profile_data.pan_number.strip().upper()

    db.commit()
    db.refresh(user)
    logger.info(f"Updated profile & bank details for user {user.username} (id: {user.id})")
    return user


# Helper to verify if target is in current user's downline tree
def is_user_in_downline(db: Session, current_user_id: int, target_user_id: int) -> bool:
    if current_user_id == target_user_id:
        return True
    
    target_user = db.query(models.User).filter(models.User.id == target_user_id).first()
    if not target_user:
        return False
        
    # Traverse up from target user to see if current_user is in the ancestor chain
    curr = target_user
    while curr.parent_id is not None:
        if curr.parent_id == current_user_id:
            return True
        curr = db.query(models.User).filter(models.User.id == curr.parent_id).first()
        if not curr:
            break
            
    return False


@app.get("/users/tree", response_model=schemas.TreeNodeResponse)
def get_user_tree(
    username: Optional[str] = None, 
    current_user: models.User = Depends(auth.get_current_user), 
    db: Session = Depends(get_db)
):
    """
    Returns the business genealogy tree starting from current user, 
    or starting from a specified downline username.
    """
    if current_user.is_admin:
        if username:
            target_user = crud.get_user_by_username(db, username)
            if not target_user:
                raise HTTPException(status_code=404, detail=f"User '{username}' not found.")
        else:
            target_user = crud.get_user_by_username(db, "rootuser")
            if not target_user:
                raise HTTPException(status_code=404, detail="Root genealogy user ('rootuser') not found.")
    else:
        target_user = current_user
        if username and username.lower() != current_user.username.lower():
            target_user = crud.get_user_by_username(db, username)
            if not target_user:
                raise HTTPException(status_code=404, detail=f"User '{username}' not found.")
                
            # Verify permissions: target user must be in the downline of the logged-in user
            if not is_user_in_downline(db, current_user.id, target_user.id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN, 
                    detail=f"Access Denied: '{username}' is not in your downline business tree."
                )
            
    tree = crud.get_genealogy_tree(db, target_user.id, current_depth=0)
    if not tree:
        raise HTTPException(status_code=404, detail="Tree structure could not be retrieved.")
    return tree


# --- Product Endpoints ---

@app.get("/products", response_model=List[schemas.ProductResponse])
def read_products(category: Optional[str] = None, search: Optional[str] = None, db: Session = Depends(get_db)):
    return crud.get_products(db, category=category, search=search)


@app.get("/products/{product_id}", response_model=schemas.ProductResponse)
def read_product(product_id: int, db: Session = Depends(get_db)):
    product = crud.get_product_by_id(db, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


# --- Order Endpoints ---

@app.post("/orders", response_model=schemas.OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    order_data: schemas.OrderCreate, 
    current_user: models.User = Depends(auth.get_current_user), 
    db: Session = Depends(get_db)
):
    if current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrators cannot place orders or purchase products."
        )
    try:
        order = crud.create_order(db, current_user, order_data)
        return order
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error placing order: {e}")
        raise HTTPException(status_code=500, detail="Error placing order.")


@app.get("/payment/config", response_model=schemas.PaymentConfigResponse)
def get_payment_config():
    """
    Returns public merchant UPI payment details for QR code rendering.
    """
    return {
        "upi_id": settings.UPI_ID,
        "upi_name": settings.UPI_NAME
    }


@app.post("/orders/{order_id}/checkout", response_model=schemas.OrderResponse)
def checkout_order(
    order_id: int, 
    checkout_data: schemas.OrderCheckoutRequest = schemas.OrderCheckoutRequest(),
    current_user: models.User = Depends(auth.get_current_user), 
    db: Session = Depends(get_db)
):
    """
    Checkout submission endpoint. Validates the order belongs to the user,
    records payment method and UPI transaction ID (UTR), and keeps the order 
    in 'pending' status awaiting administrator approval.
    """
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Unauthorized checkout.")
    if order.status == "completed":
        raise HTTPException(status_code=400, detail="Order is already approved & completed.")
    if order.status == "cancelled":
        raise HTTPException(status_code=400, detail="Order has been cancelled.")
        
    # Record payment transaction metadata
    if checkout_data.payment_method:
        order.payment_method = checkout_data.payment_method
    if checkout_data.upi_trans_id:
        order.upi_trans_id = checkout_data.upi_trans_id.strip()
    if checkout_data.upi_payer_vpa:
        order.upi_payer_vpa = checkout_data.upi_payer_vpa.strip()
    if checkout_data.payment_proof_url:
        order.payment_proof_url = checkout_data.payment_proof_url.strip()

    # Record shipping address details if provided
    if checkout_data.shipping_name:
        order.shipping_name = checkout_data.shipping_name.strip()
    if checkout_data.shipping_address:
        order.shipping_address = checkout_data.shipping_address.strip()
    if checkout_data.shipping_city:
        order.shipping_city = checkout_data.shipping_city.strip()
    if checkout_data.shipping_state:
        order.shipping_state = checkout_data.shipping_state.strip()
    if checkout_data.shipping_zip:
        order.shipping_zip = checkout_data.shipping_zip.strip()
    if checkout_data.shipping_phone:
        order.shipping_phone = checkout_data.shipping_phone.strip()

    db.commit()
    db.refresh(order)
    return order


@app.get("/orders/my", response_model=List[schemas.OrderResponse])
def get_my_orders(current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    orders = db.query(models.Order).filter(models.Order.user_id == current_user.id).order_by(models.Order.created_at.desc()).all()
    return orders


@app.put("/orders/{order_id}/cancel", response_model=schemas.OrderResponse)
def user_cancel_order(
    order_id: int,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    """
    Allows a customer to cancel their own pending order before admin approval.
    Restores product inventory stock.
    """
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Unauthorized to cancel this order.")
    if order.status != "pending":
        raise HTTPException(status_code=400, detail="Only pending orders can be cancelled.")
    
    # Restore product inventory stock and refunded wallet amount
    for item in order.items:
        product = db.query(models.Product).filter(models.Product.id == item.product_id).first()
        if product:
            product.stock += item.quantity

    crud.refund_order_wallet(db, order)
    order.status = "cancelled"
    db.commit()
    db.refresh(order)
    return order


# --- Commission & Reward Endpoints ---

@app.get("/commissions/my", response_model=List[schemas.CommissionResponse])
def get_my_commissions(current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return crud.get_user_commissions(db, current_user.id)


@app.get("/rewards/my", response_model=List[schemas.UserRankRewardResponse])
def get_my_rewards(current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    return crud.get_user_rank_rewards(db, current_user.id)


@app.get("/rewards/levels", response_model=List[schemas.LevelDefinitionResponse])
def get_level_definitions():
    from .mlm import LEVEL_CONFIG
    return list(LEVEL_CONFIG.values())


# --- Admin Endpoints ---


@app.get("/admin/stats", response_model=schemas.AdminStatsResponse)
def get_admin_stats(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    total_users = db.query(models.User).filter(models.User.is_admin == False).count()
    active_users = db.query(models.User).filter(models.User.status == "active", models.User.is_admin == False).count()
    inactive_users = db.query(models.User).filter(models.User.status == "inactive", models.User.is_admin == False).count()
    
    completed_orders = db.query(models.Order).filter(models.Order.status == "completed").all()
    total_sales_amount = sum(order.total_amount for order in completed_orders)
    total_sales_sw = sum(order.total_sw for order in completed_orders)
    
    commissions = db.query(models.Commission).all()
    total_commissions_amount = sum(c.amount for c in commissions)
    
    recent_users = db.query(models.User).filter(models.User.is_admin == False).order_by(models.User.created_at.desc()).limit(5).all()
    recent_orders = db.query(models.Order).order_by(models.Order.created_at.desc()).limit(5).all()
    
    return {
        "total_users": total_users,
        "active_users": active_users,
        "inactive_users": inactive_users,
        "total_sales_amount": total_sales_amount,
        "total_sales_sw": total_sales_sw,
        "total_commissions_amount": total_commissions_amount,
        "recent_users": recent_users,
        "recent_orders": recent_orders
    }

def serialize_product_data(data_dict: dict, db: Optional[Session] = None) -> dict:
    import json
    result = dict(data_dict)
    if "images" in result and result["images"] is not None:
        imgs = result["images"] if isinstance(result["images"], list) else [result["images"]]
        if db:
            imgs = [imgbb.resolve_image_url(db, u) for u in imgs if u]
        result["images"] = json.dumps(imgs)
        if imgs and (not result.get("image_url") or result.get("image_url") == ""):
            result["image_url"] = imgs[0]
    elif "image_url" in result and result.get("image_url") and not result.get("images"):
        resolved_img = imgbb.resolve_image_url(db, result["image_url"]) if db else result["image_url"]
        result["image_url"] = resolved_img
        result["images"] = json.dumps([resolved_img])

    if db and "image_url" in result and result.get("image_url"):
        result["image_url"] = imgbb.resolve_image_url(db, result["image_url"])

    if "colors" in result and result["colors"] is not None:
        result["colors"] = json.dumps(result["colors"] if isinstance(result["colors"], list) else [])

    if "sizes" in result and result["sizes"] is not None:
        result["sizes"] = json.dumps(result["sizes"] if isinstance(result["sizes"], list) else [])

    if "options" in result:
        if isinstance(result["options"], (dict, list)):
            result["options"] = json.dumps(result["options"])
        elif result["options"] is None:
            result["options"] = "{}"

    if "product_code" in result and result["product_code"]:
        result["product_code"] = str(result["product_code"]).strip().upper()

    return result

@app.post("/admin/products", response_model=schemas.ProductResponse, status_code=status.HTTP_201_CREATED)
def admin_create_product(
    product_data: schemas.ProductCreate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    product_dict = serialize_product_data(product_data.dict(), db=db)
    
    # If product_code is provided, check for uniqueness
    if product_dict.get("product_code"):
        existing = db.query(models.Product).filter(models.Product.product_code == product_dict["product_code"]).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"Product Code '{product_dict['product_code']}' is already in use by '{existing.name}'.")
    else:
        # Generate default unique code if not provided
        last_id = db.execute(text("SELECT COALESCE(MAX(id), 0) + 1 FROM products")).scalar() or 1
        product_dict["product_code"] = f"BW-PRD-{str(last_id).zfill(4)}"

    # Filter to only valid column attributes on the Product model
    valid_cols = {c.name for c in models.Product.__table__.columns}
    filtered_dict = {k: v for k, v in product_dict.items() if k in valid_cols}
    product = models.Product(**filtered_dict)
    db.add(product)
    db.commit()
    db.refresh(product)
    return product

@app.put("/admin/products/{product_id}", response_model=schemas.ProductResponse)
def admin_update_product(
    product_id: int,
    product_data: schemas.ProductUpdate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    update_dict = serialize_product_data(product_data.dict(exclude_unset=True), db=db)
    
    if update_dict.get("product_code"):
        existing = db.query(models.Product).filter(
            models.Product.product_code == update_dict["product_code"],
            models.Product.id != product_id
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"Product Code '{update_dict['product_code']}' is already in use by another product ({existing.name}).")

    valid_cols = {c.name for c in models.Product.__table__.columns}
    for key, value in update_dict.items():
        if key in valid_cols:
            setattr(product, key, value)
    
    # Ensure primary image_url stays synced if images was updated
    if product.images and not product.image_url:
        imgs = product.images_list
        if imgs:
            product.image_url = imgs[0]
    
    db.commit()
    db.refresh(product)
    return product

@app.delete("/admin/products/{product_id}")
def admin_delete_product(
    product_id: int,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    db.delete(product)
    db.commit()
    return {"message": f"Product '{product.name}' deleted successfully"}

@app.get("/admin/users", response_model=List[schemas.UserResponse])
def admin_get_users(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return db.query(models.User).filter(models.User.is_admin == False).order_by(models.User.id.asc()).all()

@app.get("/admin/users/{user_id}", response_model=schemas.UserResponse)
def admin_get_user_by_id(
    user_id: int,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return user

@app.put("/admin/users/{user_id}/status", response_model=schemas.UserResponse)
def admin_update_user_status(
    user_id: int,
    status_data: schemas.UserUpdateStatus,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if status_data.status not in ["active", "inactive"]:
        raise HTTPException(status_code=400, detail="Invalid status. Must be 'active' or 'inactive'.")
        
    import datetime
    if status_data.status == "active":
        if user.status != "active":
            user.activated_at = datetime.datetime.utcnow()
        user.status = "active"
    else:
        user.status = "inactive"
    db.commit()
    db.refresh(user)
    return user

@app.put("/admin/users/{user_id}/wallet", response_model=schemas.UserResponse)
def admin_adjust_user_wallet(
    user_id: int,
    wallet_data: schemas.UserUpdateWallet,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    user.wallet_balance += wallet_data.amount
    
    if wallet_data.amount != 0:
        commission = models.Commission(
            user_id=user.id,
            amount=wallet_data.amount,
            type="admin_adjustment",
            description=wallet_data.description
        )
        db.add(commission)
        
    db.commit()
    db.refresh(user)
    return user

@app.put("/admin/users/{user_id}/credentials", response_model=schemas.UserResponse)
def admin_update_user_credentials(
    user_id: int,
    cred_data: schemas.UserUpdateCredentials,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    has_changes = False

    # 1. Update username if provided and different
    if cred_data.username and cred_data.username.strip():
        new_username = cred_data.username.strip().lower()
        if new_username != user.username:
            # Check for conflict with existing users
            existing_user = db.query(models.User).filter(
                models.User.username == new_username,
                models.User.id != user.id
            ).first()
            if existing_user:
                raise HTTPException(
                    status_code=400,
                    detail=f"Username '@{new_username}' is already in use by another account."
                )

            old_username = user.username
            user.username = new_username
            has_changes = True
            logger.info(
                f"Admin @{current_admin.username} updated username for User #{user.id} "
                f"from @{old_username} to @{new_username}"
            )

    # 2. Update password if provided
    if cred_data.password and cred_data.password.strip():
        user.hashed_password = auth.get_password_hash(cred_data.password.strip())
        has_changes = True
        logger.info(f"Admin @{current_admin.username} updated password for User #{user.id} (@{user.username})")

    if not has_changes:
        raise HTTPException(
            status_code=400,
            detail="No changes detected. Please specify a new username or new password."
        )

    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@app.put("/admin/users/{user_id}/profile", response_model=schemas.UserResponse)
def admin_update_user_profile(
    user_id: int,
    profile_data: schemas.AdminUserUpdate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    from datetime import datetime

    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    # 1. Full name
    if profile_data.full_name is not None:
        clean_name = profile_data.full_name.strip()
        if clean_name:
            user.full_name = clean_name

    # 2. Phone number
    if profile_data.phone_number is not None:
        user.phone_number = profile_data.phone_number.strip()

    # 3. Email
    if profile_data.email is not None:
        clean_email = profile_data.email.strip().lower()
        if clean_email != user.email:
            existing_email = db.query(models.User).filter(
                models.User.email == clean_email,
                models.User.id != user.id
            ).first()
            if existing_email:
                raise HTTPException(
                    status_code=400,
                    detail=f"Email '{clean_email}' is already registered to another user."
                )
            user.email = clean_email

    # 4. Bank details
    if profile_data.bank_name is not None:
        user.bank_name = profile_data.bank_name.strip()
    if profile_data.bank_account_holder is not None:
        user.bank_account_holder = profile_data.bank_account_holder.strip()
    if profile_data.bank_account_number is not None:
        user.bank_account_number = profile_data.bank_account_number.strip()
    if profile_data.bank_ifsc is not None:
        user.bank_ifsc = profile_data.bank_ifsc.strip().upper()
    if profile_data.bank_branch is not None:
        user.bank_branch = profile_data.bank_branch.strip()
    if profile_data.upi_id is not None:
        user.upi_id = profile_data.upi_id.strip().lower()
    if profile_data.pan_number is not None:
        user.pan_number = profile_data.pan_number.strip().upper()

    # 5. Status
    if profile_data.status is not None:
        clean_status = profile_data.status.strip().lower()
        if clean_status in ["active", "inactive"]:
            if clean_status == "active" and user.status != "active":
                user.activated_at = datetime.utcnow()
            user.status = clean_status

    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info(
        f"Admin @{current_admin.username} updated profile & bank details for User #{user.id} (@{user.username})"
    )
    return user


@app.get("/admin/orders", response_model=List[schemas.OrderResponse])
def admin_get_orders(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return db.query(models.Order).order_by(models.Order.created_at.desc()).all()

@app.put("/admin/orders/{order_id}/status", response_model=schemas.OrderResponse)
def admin_update_order_status(
    order_id: int,
    status_data: schemas.OrderUpdateStatus,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if status_data.status not in ["pending", "completed", "cancelled"]:
        raise HTTPException(status_code=400, detail="Invalid status.")
        
    if status_data.status == "completed":
        if order.status == "completed":
            return order
        order = crud.complete_checkout(db, order)
    elif status_data.status == "cancelled":
        if order.status == "cancelled":
            return order
        if order.status == "pending":
            for item in order.items:
                product = db.query(models.Product).filter(models.Product.id == item.product_id).first()
                if product:
                    product.stock += item.quantity
                    db.add(product)
            crud.refund_order_wallet(db, order)
        order.status = "cancelled"
        db.commit()
    else:
        order.status = status_data.status
        db.commit()
        
    db.refresh(order)
    return order

@app.put("/admin/orders/{order_id}/dispatch", response_model=schemas.OrderResponse)
def admin_dispatch_order(
    order_id: int,
    dispatch_data: schemas.OrderDispatchUpdate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    """
    Updates the dispatch and postal tracking information for an order.
    Saves carrier (e.g. Speed Post / Courier), postal consignment tracking number,
    tracking website URL, dispatch timestamp, and delivery status.
    """
    import datetime
    order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
        
    order.dispatch_status = dispatch_data.dispatch_status
    if dispatch_data.courier_name:
        order.courier_name = dispatch_data.courier_name.strip()
    if dispatch_data.tracking_number is not None:
        order.tracking_number = dispatch_data.tracking_number.strip() if dispatch_data.tracking_number else None
    if dispatch_data.tracking_url is not None:
        order.tracking_url = dispatch_data.tracking_url.strip() if dispatch_data.tracking_url else None
    if dispatch_data.dispatch_notes is not None:
        order.dispatch_notes = dispatch_data.dispatch_notes.strip() if dispatch_data.dispatch_notes else None
        
    if dispatch_data.dispatch_status in ["dispatched", "in_transit"] and not order.dispatched_at:
        order.dispatched_at = datetime.datetime.utcnow()
    elif dispatch_data.dispatch_status == "delivered":
        if not order.dispatched_at:
            order.dispatched_at = datetime.datetime.utcnow()
        if not order.delivered_at:
            order.delivered_at = datetime.datetime.utcnow()
            
    db.commit()
    db.refresh(order)
    return order

@app.get("/admin/commissions", response_model=List[schemas.CommissionResponse])
def admin_get_commissions(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return db.query(models.Commission).order_by(models.Commission.created_at.desc()).all()


@app.get("/admin/rewards", response_model=List[schemas.UserRankRewardResponse])
def admin_get_rewards(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return crud.get_all_rank_rewards(db)


@app.post("/admin/rewards/process", response_model=schemas.RewardProcessResponse)
def admin_process_monthly_rewards(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    from .mlm import process_pending_monthly_rewards, evaluate_and_award_levels
    evaluate_and_award_levels(db)
    res = process_pending_monthly_rewards(db)
    return {
        "processed_count": res["processed_count"],
        "total_disbursed": res["total_disbursed"],
        "message": f"Successfully processed {res['processed_count']} monthly royalty payments totaling ₹{res['total_disbursed']:,.2f}."
    }



@app.post("/admin/upload")
def admin_upload_image(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    """
    Saves an uploaded image locally under the static directory for immediate preview,
    records it in image_uploads, queues an asynchronous background task to upload to ImgBB,
    and returns its public URL path.
    """
    import time
    static_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
    os.makedirs(static_path, exist_ok=True)
    
    clean_filename = "".join(c for c in file.filename if c.isalnum() or c in "._-").strip()
    if not clean_filename:
        clean_filename = "product_image.jpg"
        
    unique_name = f"{int(time.time() * 1000)}_{clean_filename}"
    file_path = os.path.join(static_path, unique_name)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        file_size = os.path.getsize(file_path)
        logger.info(f"Image uploaded successfully: {unique_name} ({file_size} bytes)")
        base_url = str(request.base_url).rstrip("/")
        local_url = f"{base_url}/static/{unique_name}"

        # Record upload in image_uploads table
        upload_record = models.ImageUpload(
            local_filename=unique_name,
            local_url=local_url,
            file_size=file_size,
            status="pending"
        )
        db.add(upload_record)
        db.commit()
        db.refresh(upload_record)

        # Queue background worker to upload to ImgBB and sync references
        background_tasks.add_task(imgbb.background_upload_to_imgbb, upload_record.id)

        return {
            "image_url": local_url,
            "upload_id": upload_record.id,
            "status": "pending_background_cloud_sync"
        }
    except Exception as e:
        logger.error(f"Error copying upload buffer: {e}")
        raise HTTPException(status_code=500, detail="Could not save file buffer locally.")


@app.post("/admin/upload-multiple")
def admin_upload_multiple_images(
    request: Request,
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    """
    Saves multiple uploaded product photos/views locally under the static directory,
    records each in image_uploads, queues background tasks to upload to ImgBB,
    and returns their public absolute URL paths.
    """
    import time
    static_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
    os.makedirs(static_path, exist_ok=True)
    base_url = str(request.base_url).rstrip("/")
    uploaded_urls = []

    for idx, file in enumerate(files):
        clean_filename = "".join(c for c in file.filename if c.isalnum() or c in "._-").strip()
        if not clean_filename:
            clean_filename = f"view_{idx + 1}.jpg"
        unique_name = f"{int(time.time() * 1000)}_{idx}_{clean_filename}"
        file_path = os.path.join(static_path, unique_name)
        try:
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            file_size = os.path.getsize(file_path)
            local_url = f"{base_url}/static/{unique_name}"
            uploaded_urls.append(local_url)

            # Record upload
            upload_record = models.ImageUpload(
                local_filename=unique_name,
                local_url=local_url,
                file_size=file_size,
                status="pending"
            )
            db.add(upload_record)
            db.commit()
            db.refresh(upload_record)

            # Queue background task for ImgBB
            background_tasks.add_task(imgbb.background_upload_to_imgbb, upload_record.id)

        except Exception as e:
            logger.error(f"Error saving file {file.filename}: {e}")
            raise HTTPException(status_code=500, detail=f"Could not save file {file.filename}")

    return {"image_urls": uploaded_urls}


# --- ImgBB Cloud Settings & Background Sync Endpoints ---

@app.get("/admin/settings/imgbb", response_model=schemas.ImgBBSettingsResponse)
def admin_get_imgbb_settings(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    key = imgbb.get_effective_imgbb_key(db)
    total = db.query(models.ImageUpload).count()
    completed = db.query(models.ImageUpload).filter(models.ImageUpload.status == "completed").count()
    pending = db.query(models.ImageUpload).filter(models.ImageUpload.status.in_(["pending", "uploading"])).count()
    failed = db.query(models.ImageUpload).filter(models.ImageUpload.status == "failed").count()

    return schemas.ImgBBSettingsResponse(
        api_key_configured=bool(key),
        masked_key=imgbb.mask_api_key(key),
        total_images=total,
        completed_images=completed,
        pending_images=pending,
        failed_images=failed
    )


@app.post("/admin/settings/imgbb")
def admin_update_imgbb_key(
    data: schemas.ImgBBKeyUpdate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    clean_key = data.api_key.strip() if data.api_key else ""
    setting = db.query(models.SystemSetting).filter(models.SystemSetting.key == "imgbb_api_key").first()
    if not setting:
        setting = models.SystemSetting(
            key="imgbb_api_key",
            value=clean_key,
            description="ImgBB Cloud API Key"
        )
        db.add(setting)
    else:
        setting.value = clean_key
    db.commit()

    return {
        "message": "ImgBB API Key updated successfully.",
        "api_key_configured": bool(clean_key),
        "masked_key": imgbb.mask_api_key(clean_key)
    }


@app.post("/admin/imgbb/test", response_model=schemas.ImgBBTestResponse)
def admin_test_imgbb_key(
    data: schemas.ImgBBTestRequest,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    test_key = data.api_key.strip() if (data.api_key and data.api_key.strip()) else imgbb.get_effective_imgbb_key(db)
    if not test_key:
        raise HTTPException(status_code=400, detail="No ImgBB API Key provided or configured.")

    valid, msg = imgbb.test_imgbb_key(test_key)
    return schemas.ImgBBTestResponse(success=valid, message=msg)


@app.post("/admin/imgbb/sync-all")
def admin_sync_all_images(
    background_tasks: BackgroundTasks,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    key = imgbb.get_effective_imgbb_key(db)
    if not key:
        raise HTTPException(
            status_code=400,
            detail="Cannot sync to ImgBB: Please configure your ImgBB API Key in Settings first."
        )

    # Queue all pending and failed images
    targets = db.query(models.ImageUpload).filter(
        models.ImageUpload.status.in_(["pending", "failed"])
    ).all()

    for item in targets:
        item.status = "pending"
        item.error_message = None
        background_tasks.add_task(imgbb.background_upload_to_imgbb, item.id)

    db.commit()
    return {
        "message": f"Queued {len(targets)} images for background ImgBB upload.",
        "queued_count": len(targets)
    }


@app.get("/admin/imgbb/images", response_model=List[schemas.ImageUploadResponse])
def admin_get_image_uploads(
    limit: int = 50,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return db.query(models.ImageUpload).order_by(models.ImageUpload.id.desc()).limit(limit).all()


# --- Category Management Endpoints ---

@app.get("/categories", response_model=List[schemas.CategoryResponse])
def get_categories(db: Session = Depends(get_db)):
    return db.query(models.Category).order_by(models.Category.name.asc()).all()


@app.post("/admin/categories", response_model=schemas.CategoryResponse)
def admin_create_category(
    category_data: schemas.CategoryCreate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    # Check if category with the same name already exists
    existing = db.query(models.Category).filter(models.Category.name == category_data.name).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Category with name '{category_data.name}' already exists."
        )
    
    category = models.Category(
        name=category_data.name,
        image_url=imgbb.resolve_image_url(db, category_data.image_url)
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@app.put("/admin/categories/{category_id}", response_model=schemas.CategoryResponse)
def admin_update_category(
    category_id: int,
    category_data: schemas.CategoryUpdate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found.")
        
    if category_data.name is not None:
        # Check if name is taken by another category
        existing = db.query(models.Category).filter(
            models.Category.name == category_data.name,
            models.Category.id != category_id
        ).first()
        if existing:
            raise HTTPException(
                status_code=400,
                detail=f"Category with name '{category_data.name}' already exists."
            )
        category.name = category_data.name
        
    if category_data.image_url is not None:
        category.image_url = imgbb.resolve_image_url(db, category_data.image_url)
        
    db.commit()
    db.refresh(category)
    return category


@app.delete("/admin/categories/{category_id}")
def admin_delete_category(
    category_id: int,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    category = db.query(models.Category).filter(models.Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found.")
        
    db.delete(category)
    db.commit()
    return {"message": "Category deleted successfully"}


# --- Plan A & Plan B Package Endpoints ---

@app.post("/packages/subscribe", response_model=schemas.PackageOrderResponse)
def user_subscribe_package(
    data: schemas.PackageSubscribeRequest,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    """
    Submits a new subscription order for Plan A (Instant Purchase ₹3,000)
    or Plan B (Advance Purchase ₹3,000).
    """
    plan = data.plan_type.lower().strip()
    allowed_plans = ["plan_a", "plan_b", "franchise_25k", "franchise_50k", "franchise_100k", "franchise"]
    if plan not in allowed_plans:
        raise HTTPException(status_code=400, detail="Invalid plan type selected.")

    # If payment proof uploaded, resolve image URL
    if data.payment_proof_url:
        data.payment_proof_url = imgbb.resolve_image_url(db, data.payment_proof_url)

    pkg_order = crud.create_package_order(db, current_user, data)
    logger.info(f"User @{current_user.username} submitted package subscription for {plan.upper()} (₹{pkg_order.tier_amount})")
    return pkg_order


@app.get("/packages/my-orders", response_model=List[schemas.PackageOrderResponse])
def get_my_package_orders(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    return crud.get_user_package_orders(db, current_user.id)


@app.get("/packages/my-cashbacks", response_model=List[schemas.MonthlyCashbackResponse])
def get_my_monthly_cashbacks(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    return crud.get_user_monthly_cashbacks(db, current_user.id)


@app.get("/packages/config", response_model=schemas.PackageSWConfigResponse)
def get_member_package_config(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    return crud.get_package_sw_config(db)


@app.get("/admin/packages/config", response_model=schemas.PackageSWConfigResponse)
def admin_get_package_config(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return crud.get_package_sw_config(db)


@app.put("/admin/packages/config", response_model=schemas.PackageSWConfigResponse)
def admin_update_package_config(
    config: schemas.PackageSWConfigUpdate,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    updated = crud.update_package_sw_config(
        db,
        config.plan_a_sw,
        config.plan_b_sw,
        config.franchise_25k_sw,
        config.franchise_50k_sw,
        config.franchise_100k_sw,
        config.franchise_monthly_roi_pct,
        config.franchise_roi_months,
    )
    logger.info(f"Admin @{current_admin.username} updated package & franchise config: {updated}")
    return updated


@app.get("/admin/packages", response_model=List[schemas.PackageOrderResponse])
def admin_get_package_orders(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return crud.get_all_package_orders(db)


class PackageOrderAction(schemas.BaseModel):
    admin_notes: Optional[str] = None


@app.put("/admin/packages/{package_order_id}/approve", response_model=schemas.PackageOrderResponse)
def admin_approve_package_order(
    package_order_id: int,
    action: Optional[PackageOrderAction] = None,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    try:
        notes = action.admin_notes if action else None
        pkg_order = crud.approve_package_order(db, package_order_id, notes)
        logger.info(f"Admin @{current_admin.username} approved package order #{package_order_id} for user #{pkg_order.user_id}")
        return pkg_order
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.put("/admin/packages/{package_order_id}/reject", response_model=schemas.PackageOrderResponse)
def admin_reject_package_order(
    package_order_id: int,
    action: Optional[PackageOrderAction] = None,
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    try:
        notes = action.admin_notes if action else None
        pkg_order = crud.reject_package_order(db, package_order_id, notes)
        logger.info(f"Admin @{current_admin.username} rejected package order #{package_order_id}")
        return pkg_order
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/admin/cashbacks", response_model=List[schemas.MonthlyCashbackResponse])
def admin_get_monthly_cashbacks(
    current_admin: models.User = Depends(auth.get_current_admin),
    db: Session = Depends(get_db)
):
    return crud.get_all_monthly_cashbacks(db)


@app.post("/packages/upload-proof")
def user_upload_payment_proof(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db)
):
    """Allows an authenticated member to upload a UPI payment proof screenshot for a package subscription."""
    import time
    static_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
    os.makedirs(static_path, exist_ok=True)

    clean_filename = "".join(c for c in (file.filename or "proof.jpg") if c.isalnum() or c in "._-").strip() or "proof.jpg"
    unique_name = f"proof_{current_user.id}_{int(time.time() * 1000)}_{clean_filename}"
    file_path = os.path.join(static_path, unique_name)

    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        file_size = os.path.getsize(file_path)
        base_url = str(request.base_url).rstrip("/")
        local_url = f"{base_url}/static/{unique_name}"

        upload_record = models.ImageUpload(
            local_filename=unique_name,
            local_url=local_url,
            file_size=file_size,
            status="pending"
        )
        db.add(upload_record)
        db.commit()
        db.refresh(upload_record)
        background_tasks.add_task(imgbb.background_upload_to_imgbb, upload_record.id)
        return {"image_url": local_url, "upload_id": upload_record.id}
    except Exception as e:
        logger.error(f"Error saving package payment proof: {e}")
        raise HTTPException(status_code=500, detail="Could not save payment proof image.")

