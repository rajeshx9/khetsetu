"""KhetSetu FastAPI Backend — REST APIs, Static Frontend Serving, and Twilio-ready WhatsApp Webhook."""

from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import re
import time
from typing import Optional
from xml.sax.saxutils import escape

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from auth import (
    create_access_token,
    get_current_user,
    get_optional_user,
    hash_password,
    serialize_user,
    verify_password,
)
from database import Base, SessionLocal, engine, get_db
from locations import reverse_geocode_india, search_indian_locations
from models import (
    AgentAssignment,
    AreaAgent,
    BuyerOrder,
    FarmerPayout,
    FarmerSubmission,
    OtpVerification,
    PoolShipment,
    UserAccount,
    VillageCluster,
    VirtualPool,
)
from seed import seed_database, seed_demo_users
from services import (
    CROPS_CATALOG,
    _now_label,
    distribute_pool_payouts,
    ensure_district_ecosystem,
    ensure_pool_shipment,
    ensure_submission_payout,
    get_crop_market_insights,
    handle_whatsapp_message,
    place_buyer_order,
    process_farmer_crop_submission,
    serialize_agent,
    serialize_pool,
    serialize_shipment,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"


def _ensure_migrations() -> None:
    """Add new columns safely to existing SQLite databases created prior to auth/agent workflow."""
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        for tbl in ("farmer_submissions", "buyer_orders"):
            cols = [row[1] for row in conn.execute(text(f"PRAGMA table_info({tbl})")).fetchall()]
            if cols and "user_id" not in cols:
                conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN user_id INTEGER"))

        user_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(users)")).fetchall()]
        if user_cols:
            for col_name, col_type in [
                ("agent_id", "INTEGER"),
                ("bank_account_holder", "VARCHAR(120) DEFAULT ''"),
                ("bank_name", "VARCHAR(120) DEFAULT ''"),
                ("bank_account_number", "VARCHAR(40) DEFAULT ''"),
                ("bank_ifsc", "VARCHAR(24) DEFAULT ''"),
                ("bank_upi", "VARCHAR(80) DEFAULT ''"),
            ]:
                if col_name not in user_cols:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}"))

        ord_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(buyer_orders)")).fetchall()]
        if ord_cols:
            for col_name, col_type in [
                ("amount_paid_inr", "FLOAT DEFAULT 0.0"),
                ("payment_stage", "VARCHAR(32) DEFAULT '50_percent_paid'"),
                ("paid_50_at", "VARCHAR(64) DEFAULT ''"),
                ("paid_30_at", "VARCHAR(64) DEFAULT ''"),
                ("paid_20_at", "VARCHAR(64) DEFAULT ''"),
            ]:
                if col_name not in ord_cols:
                    conn.execute(text(f"ALTER TABLE buyer_orders ADD COLUMN {col_name} {col_type}"))

        asg_cols = [row[1] for row in conn.execute(text("PRAGMA table_info(agent_assignments)")).fetchall()]
        if asg_cols:
            for col_name, col_type in [
                ("visit_scheduled_at", "VARCHAR(64) DEFAULT ''"),
                ("visit_notes", "TEXT DEFAULT ''"),
                ("quality_grade", "VARCHAR(40) DEFAULT ''"),
                ("quality_notes", "TEXT DEFAULT ''"),
                ("approved_at", "VARCHAR(64) DEFAULT ''"),
            ]:
                if col_name not in asg_cols:
                    conn.execute(text(f"ALTER TABLE agent_assignments ADD COLUMN {col_name} {col_type}"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_migrations()
    db = SessionLocal()
    try:
        seed_database(db)
        seed_demo_users(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="KhetSetu — Integrated B2B Crop Pooling Platform",
    description="Connects small rural farmers directly with corporate bulk buyers via private virtual pooling and local area agents.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------- Pydantic Request Schemas --------------------
class SendOtpRequest(BaseModel):
    email: str = Field("", max_length=140)
    phone: str = Field("", max_length=24)


class VerifyOtpRequest(BaseModel):
    target: str = Field(..., min_length=3, max_length=140)
    otp_code: str = Field(..., min_length=6, max_length=6)


class RegisterRequest(BaseModel):
    role: str = Field(..., pattern="^(farmer|buyer)$")
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field("", max_length=140)
    phone: str = Field("", max_length=24)
    password: str = Field(..., min_length=4, max_length=100)
    otp_code: str = Field("", max_length=6)
    company_name: str = Field("", max_length=160)
    village: str = Field(..., min_length=2, max_length=120)
    district: str = Field("", max_length=120)
    state: str = Field("", max_length=100)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address_label: str = Field("", max_length=255)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=140)
    password: str = Field(..., min_length=3, max_length=100)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    company_name: Optional[str] = Field(None, max_length=160)
    village: Optional[str] = Field(None, min_length=2, max_length=120)
    district: Optional[str] = Field(None, max_length=120)
    state: Optional[str] = Field(None, max_length=100)
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address_label: Optional[str] = Field(None, max_length=255)


class AgentVisitScheduleRequest(BaseModel):
    visit_datetime: str = Field(..., min_length=4, max_length=64)
    notes: str = Field("", max_length=400)


class AgentQualityCheckRequest(BaseModel):
    quality_grade: str = Field(..., pattern="^(verified_grade_a|verified_organic|grade_b)$")
    notes: str = Field("", max_length=400)


class AgentApproveRequest(BaseModel):
    notes: str = Field("", max_length=400)


class FarmerBankDetailsRequest(BaseModel):
    account_holder_name: str = Field(..., min_length=2, max_length=120)
    bank_name: str = Field(..., min_length=2, max_length=120)
    account_number: str = Field(..., min_length=6, max_length=32)
    ifsc_code: str = Field(..., min_length=4, max_length=20)
    upi_id: str = Field("", max_length=80)


class AgentLogisticsUpdateRequest(BaseModel):
    current_stage: str = Field(
        ...,
        pattern="^(ready_for_loading|loading_completed|in_transit|out_for_delivery|delivered)$",
    )
    current_location: str = Field(..., min_length=2, max_length=180)
    checkpoint_time: str = Field("", max_length=64)
    expected_delivery_date: str = Field("", max_length=64)
    expected_payment_date: str = Field("", max_length=64)
    note: str = Field("", max_length=300)


class FarmerCropCreate(BaseModel):
    farmer_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=6, max_length=24)
    village: str = Field(..., min_length=2, max_length=120)
    district: str = Field("", max_length=120)
    crop_type: str = Field(..., min_length=2, max_length=40)
    quantity_kg: int = Field(..., ge=200, le=100000)
    expected_ready_date: str = Field("", max_length=32)
    source: str = Field("web", max_length=24)


class BuyerOrderCreate(BaseModel):
    pool_id: int
    buyer_company: str = Field(..., min_length=2, max_length=160)
    contact_person: str = Field(..., min_length=2, max_length=120)
    buyer_phone: str = Field(..., min_length=6, max_length=24)
    buyer_email: str = Field(..., min_length=4, max_length=120)
    ordered_kg: int = Field(..., ge=50, le=100000)
    delivery_city: str = Field(..., min_length=2, max_length=120)
    notes: str = Field("", max_length=500)


# -------------------- API Endpoints --------------------
@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    return {
        "status": "ok",
        "service": "KhetSetu API",
        "pools_count": db.query(VirtualPool).count(),
        "agents_count": db.query(AreaAgent).count(),
    }


@app.get("/api/metadata")
def get_metadata(db: Session = Depends(get_db)):
    pools = db.query(VirtualPool).all()
    clusters = db.query(VillageCluster).all()
    total_pooled_kg = sum(p.current_quantity_kg for p in pools)
    total_farmers = sum(p.farmer_count for p in pools)
    ready_lots = sum(1 for p in pools if p.status == "ready_for_sale")
    orders_count = db.query(BuyerOrder).count()

    return {
        "crops": list(CROPS_CATALOG.values()),
        "clusters": [
            {
                "id": cl.id,
                "cluster_code": cl.cluster_code,
                "village_name_en": cl.village_name_en,
                "village_name_hi": cl.village_name_hi,
                "district_en": cl.district_en,
                "district_hi": cl.district_hi,
                "state_en": cl.state_en,
                "state_hi": cl.state_hi,
            }
            for cl in clusters
        ],
        "stats": {
            "total_pooled_kg": total_pooled_kg,
            "total_farmers_connected": max(total_farmers, db.query(FarmerSubmission).count()),
            "active_pools_count": len([p for p in pools if p.status != "sold"]),
            "ready_lots_count": ready_lots,
            "buyer_orders_count": orders_count,
            "middlemen_removed": "100%",
        },
    }


@app.get("/api/crops/{crop_key}/market-insights")
def crop_market_insights(crop_key: str, db: Session = Depends(get_db)):
    """Return live quality-wise mandi vs KhetSetu rates, demand in kg, forecast & Hold/Sell advice."""
    if crop_key.lower() not in CROPS_CATALOG:
        raise HTTPException(status_code=404, detail="Crop not found")
    return get_crop_market_insights(db, crop_key.lower())


def _normalize_phone(raw_phone: str) -> str:
    digits = re.sub(r"\D", "", raw_phone or "")
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[-10:]
    return digits


def _hash_otp(target: str, code: str) -> str:
    return hashlib.sha256(f"khetsetu-otp:{target}:{code}".encode("utf-8")).hexdigest()


def _resolve_otp_target(email: str, phone: str) -> tuple[str, str]:
    clean_phone = _normalize_phone(phone)
    clean_email = (email or "").strip().lower()
    if clean_phone and len(clean_phone) >= 10:
        return clean_phone, "phone"
    if clean_email and "@" in clean_email:
        return clean_email, "email"
    raise HTTPException(status_code=400, detail="Enter a valid 10-digit Mobile Number or Gmail/Email to receive OTP.")


@app.post("/api/auth/send-otp")
def send_registration_otp(payload: SendOtpRequest, db: Session = Depends(get_db)):
    clean_email = (payload.email or "").strip().lower() or None
    clean_phone = _normalize_phone(payload.phone) or None
    if clean_email and db.query(UserAccount).filter(UserAccount.email == clean_email).first():
        raise HTTPException(status_code=400, detail="This Gmail/Email is already registered.")
    if clean_phone and db.query(UserAccount).filter(UserAccount.phone == clean_phone).first():
        raise HTTPException(status_code=400, detail="This Mobile Number is already registered.")

    target, channel = _resolve_otp_target(payload.email, payload.phone)
    otp_code = f"{random.randint(100000, 999999)}"
    now_ts = int(time.time())

    # Invalidate prior OTPs for this target
    db.query(OtpVerification).filter(OtpVerification.target == target).delete()
    db.add(
        OtpVerification(
            target=target,
            channel=channel,
            otp_hash=_hash_otp(target, otp_code),
            expires_at_ts=now_ts + 300,
            verified=0,
            attempts=0,
        )
    )
    db.commit()

    resp = {
        "success": True,
        "target": target,
        "channel": channel,
        "expires_in_seconds": 300,
    }
    if os.getenv("KHETSETU_HIDE_DEMO_OTP", "0") != "1":
        resp["demo_otp"] = otp_code
    return resp


@app.post("/api/auth/verify-otp")
def verify_registration_otp(payload: VerifyOtpRequest, db: Session = Depends(get_db)):
    raw = payload.target.strip()
    target = raw.lower() if "@" in raw else _normalize_phone(raw)
    record = (
        db.query(OtpVerification)
        .filter(OtpVerification.target == target)
        .order_by(OtpVerification.id.desc())
        .first()
    )
    if record is None:
        raise HTTPException(status_code=400, detail="No OTP found. Please request a new OTP.")
    if int(time.time()) > record.expires_at_ts:
        raise HTTPException(status_code=400, detail="OTP expired. Please request a new OTP.")
    if record.attempts >= 5:
        raise HTTPException(status_code=400, detail="Too many wrong attempts. Request a new OTP.")

    if record.otp_hash != _hash_otp(target, payload.otp_code.strip()):
        record.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid OTP code. Please try again.")

    record.verified = 1
    db.commit()
    return {"success": True, "verified": True, "target": target, "channel": record.channel}


@app.post("/api/auth/register")
def register_user(payload: RegisterRequest, db: Session = Depends(get_db)):
    clean_email = (payload.email or "").strip().lower() or None
    clean_phone = _normalize_phone(payload.phone) or None
    if not clean_email and not clean_phone:
        raise HTTPException(status_code=400, detail="Please provide Gmail/Email or Mobile Number.")

    if clean_email and db.query(UserAccount).filter(UserAccount.email == clean_email).first():
        raise HTTPException(status_code=400, detail="This Gmail/Email is already registered.")
    if clean_phone and db.query(UserAccount).filter(UserAccount.phone == clean_phone).first():
        raise HTTPException(status_code=400, detail="This Mobile Number is already registered.")

    # Enforce OTP verification on registration
    candidate_targets = [t for t in (clean_phone, clean_email) if t]
    now_ts = int(time.time())
    otp_record = (
        db.query(OtpVerification)
        .filter(OtpVerification.target.in_(candidate_targets), OtpVerification.expires_at_ts >= now_ts)
        .order_by(OtpVerification.id.desc())
        .first()
    )
    if otp_record is None:
        raise HTTPException(status_code=400, detail="OTP verification required. Please send and verify OTP first.")

    if otp_record.verified != 1:
        code_in = (payload.otp_code or "").strip()
        if not code_in or otp_record.otp_hash != _hash_otp(otp_record.target, code_in):
            raise HTTPException(status_code=400, detail="Please verify your 6-digit OTP before creating account.")

    # Consume OTP record once registration proceeds
    db.query(OtpVerification).filter(OtpVerification.target.in_(candidate_targets)).delete(synchronize_session="fetch")

    label = payload.address_label.strip() or ", ".join(
        p for p in [payload.village.strip(), payload.district.strip(), payload.state.strip()] if p
    )

    user = UserAccount(
        user_code=f"KS-USR-{random.randint(3000, 9999)}",
        role=payload.role,
        full_name=payload.full_name.strip(),
        email=clean_email,
        phone=clean_phone,
        password_hash=hash_password(payload.password),
        company_name=payload.company_name.strip() if payload.role == "buyer" else "",
        village=payload.village.strip(),
        district=payload.district.strip() or payload.village.strip(),
        state=payload.state.strip() or "India",
        latitude=payload.latitude,
        longitude=payload.longitude,
        address_label=label,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Ensure multiple villages, pools & local Area Agents exist for this user's district
    ensure_district_ecosystem(db, user.village, user.district, user.state)

    token = create_access_token(user.id, user.role)
    return {"success": True, "token": token, "user": serialize_user(user)}


@app.post("/api/auth/login")
def login_user(payload: LoginRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip()
    user = None
    if "@" in ident:
        user = db.query(UserAccount).filter(UserAccount.email == ident.lower()).first()
    else:
        phone = _normalize_phone(ident)
        user = db.query(UserAccount).filter(UserAccount.phone == phone).first()

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid Gmail/Mobile or password.")

    ensure_district_ecosystem(db, user.village, user.district, user.state)
    token = create_access_token(user.id, user.role)
    return {"success": True, "token": token, "user": serialize_user(user)}


@app.get("/api/auth/me")
def get_my_profile(current_user: UserAccount = Depends(get_current_user)):
    return {"user": serialize_user(current_user)}


@app.put("/api/auth/profile")
def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: UserAccount = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.company_name is not None and current_user.role == "buyer":
        current_user.company_name = payload.company_name.strip()
    if payload.village is not None:
        current_user.village = payload.village.strip()
    if payload.district is not None:
        current_user.district = payload.district.strip()
    if payload.state is not None:
        current_user.state = payload.state.strip()
    if payload.latitude is not None:
        current_user.latitude = payload.latitude
    if payload.longitude is not None:
        current_user.longitude = payload.longitude
    if payload.address_label is not None:
        current_user.address_label = payload.address_label.strip()
    db.commit()
    db.refresh(current_user)
    ensure_district_ecosystem(db, current_user.village, current_user.district, current_user.state)
    return {"success": True, "user": serialize_user(current_user)}


@app.get("/api/locations/search")
def location_typeahead(q: str = Query("", min_length=0)):
    """3-letter typeahead Indian location search API."""
    if len(q.strip()) < 3:
        return {"query": q, "min_chars": 3, "locations": []}
    return {"query": q, "locations": search_indian_locations(q)}


@app.get("/api/locations/reverse")
def location_reverse(lat: float = Query(...), lng: float = Query(...)):
    """Reverse geocode map coordinates into Village, District, State."""
    return {"location": reverse_geocode_india(lat, lng)}


def _require_buyer(current_user: UserAccount = Depends(get_current_user)) -> UserAccount:
    if current_user.role != "buyer":
        raise HTTPException(status_code=403, detail="Corporate Buyer login required to access B2B Buyer Dashboard.")
    return current_user


def _require_farmer(current_user: UserAccount = Depends(get_current_user)) -> UserAccount:
    if current_user.role != "farmer":
        raise HTTPException(status_code=403, detail="Farmer login required to access Farmer Dashboard.")
    return current_user


def _require_agent(current_user: UserAccount = Depends(get_current_user)) -> UserAccount:
    if current_user.role != "agent":
        raise HTTPException(status_code=403, detail="KhetSetu Area Agent login required to access Agent Dashboard.")
    return current_user


@app.post("/api/account/farmer/bank-details")
def save_farmer_bank_details(
    payload: FarmerBankDetailsRequest,
    current_user: UserAccount = Depends(_require_farmer),
    db: Session = Depends(get_db),
):
    """Save Farmer bank account details unlocked after approval and release any pending loaded payouts."""
    current_user.bank_account_holder = payload.account_holder_name.strip()
    current_user.bank_name = payload.bank_name.strip()
    current_user.bank_account_number = payload.account_number.strip()
    current_user.bank_ifsc = payload.ifsc_code.strip().upper()
    current_user.bank_upi = payload.upi_id.strip()
    db.flush()

    subs = (
        db.query(FarmerSubmission)
        .filter(
            (FarmerSubmission.user_id == current_user.id)
            | ((FarmerSubmission.phone == current_user.phone) if current_user.phone else False)
        )
        .all()
    )
    touched_pools = {s.pool_id for s in subs}
    for pid in touched_pools:
        p = db.query(VirtualPool).filter(VirtualPool.id == pid).first()
        if p:
            distribute_pool_payouts(db, p)

    db.commit()
    db.refresh(current_user)
    return {"success": True, "user": serialize_user(current_user)}


@app.get("/api/account/farmer/dashboard")
def get_farmer_dashboard(
    current_user: UserAccount = Depends(_require_farmer),
    db: Session = Depends(get_db),
):
    subs = (
        db.query(FarmerSubmission)
        .filter(
            (FarmerSubmission.user_id == current_user.id)
            | ((FarmerSubmission.phone == current_user.phone) if current_user.phone else False)
        )
        .order_by(FarmerSubmission.id.desc())
        .all()
    )
    items = []
    approved_items = []
    total_kg = 0
    total_paid_inr = 0.0
    for s in subs:
        total_kg += s.quantity_kg
        crop = CROPS_CATALOG.get(s.crop_key, CROPS_CATALOG["potato"])
        pool = db.query(VirtualPool).filter(VirtualPool.id == s.pool_id).first()
        agent = db.query(AreaAgent).filter(AreaAgent.id == s.agent_id).first()
        asg = db.query(AgentAssignment).filter(AgentAssignment.submission_id == s.id).first()
        shp = ensure_pool_shipment(db, pool) if pool else None
        payout = ensure_submission_payout(db, s, pool) if pool else None
        if payout and payout.payout_status == "paid":
            total_paid_inr += payout.net_payout_inr

        entry = {
            "tracking_code": s.tracking_code,
            "crop_key": s.crop_key,
            "crop_name_hi": crop["name_hi"],
            "crop_name_en": crop["name_en"],
            "crop_emoji": crop["emoji"],
            "quantity_kg": s.quantity_kg,
            "expected_ready_date": s.expected_ready_date,
            "source": s.source,
            "village": s.village_input,
            "pool": serialize_pool(pool) if pool else None,
            "agent": serialize_agent(agent) if agent else None,
            "assignment": {
                "status": asg.status,
                "visit_scheduled_at": asg.visit_scheduled_at or "",
                "quality_grade": asg.quality_grade or "",
                "approved_at": asg.approved_at or "",
            }
            if asg
            else None,
            "shipment": serialize_shipment(shp) if shp else None,
            "payout": {
                "payout_code": payout.payout_code,
                "gross_inr": payout.gross_inr,
                "transport_charge_inr": payout.transport_charge_inr,
                "service_fee_inr": payout.service_fee_inr,
                "net_payout_inr": payout.net_payout_inr,
                "payout_status": payout.payout_status,
                "expected_payment_date": payout.expected_payment_date or "",
                "paid_at": payout.paid_at or "",
                "tx_ref": payout.tx_ref or "",
            }
            if payout
            else None,
            "created_at": s.created_at.isoformat() if s.created_at else "",
        }
        items.append(entry)
        if asg and asg.status == "approved":
            approved_items.append(entry)

    db.commit()
    return {
        "profile": serialize_user(current_user),
        "summary": {
            "total_submissions": len(items),
            "approved_count": len(approved_items),
            "total_kg_listed": total_kg,
            "total_paid_inr": round(total_paid_inr, 2),
        },
        "submissions": items,
        "approved_crops": approved_items,
    }


@app.get("/api/account/buyer/dashboard")
def get_buyer_dashboard(
    current_user: UserAccount = Depends(_require_buyer),
    db: Session = Depends(get_db),
):
    orders = (
        db.query(BuyerOrder)
        .filter(
            (BuyerOrder.user_id == current_user.id)
            | ((BuyerOrder.buyer_email == current_user.email) if current_user.email else False)
        )
        .order_by(BuyerOrder.id.desc())
        .all()
    )
    items = []
    total_kg = 0
    total_inr = 0.0
    total_paid_inr = 0.0
    for o in orders:
        total_kg += o.ordered_kg
        total_inr += o.total_amount_inr
        paid_now = o.amount_paid_inr if o.amount_paid_inr > 0 else round(o.total_amount_inr * 0.50, 2)
        total_paid_inr += paid_now
        pool = o.pool
        crop = CROPS_CATALOG.get(pool.crop_key, CROPS_CATALOG["potato"])
        agent = pool.cluster.agent
        shp = ensure_pool_shipment(db, pool)
        payouts = db.query(FarmerPayout).filter(FarmerPayout.pool_id == pool.id).all()
        items.append(
            {
                "order_code": o.order_code,
                "pool_id": pool.id,
                "pool_code": pool.pool_code,
                "crop_name_hi": crop["name_hi"],
                "crop_name_en": crop["name_en"],
                "crop_emoji": crop["emoji"],
                "ordered_kg": o.ordered_kg,
                "agreed_price_per_kg": o.agreed_price_per_kg,
                "total_amount_inr": o.total_amount_inr,
                "amount_paid_inr": paid_now,
                "remaining_amount_inr": round(max(0.0, o.total_amount_inr - paid_now), 2),
                "payment_stage": o.payment_stage or "50_percent_paid",
                "paid_50_at": o.paid_50_at or "",
                "paid_30_at": o.paid_30_at or "",
                "paid_20_at": o.paid_20_at or "",
                "delivery_city": o.delivery_city,
                "status": o.status,
                "shipment": serialize_shipment(shp),
                "escrow_distribution": {
                    "farmers_count": pool.farmer_count,
                    "distributed_records": sum(1 for p in payouts if p.payout_status == "paid"),
                    "total_farmer_net_inr": round(sum(p.net_payout_inr for p in payouts), 2),
                },
                "agent": serialize_agent(agent),
                "created_at": o.created_at.isoformat() if o.created_at else "",
            }
        )

    db.commit()
    return {
        "profile": serialize_user(current_user),
        "summary": {
            "total_orders": len(items),
            "total_kg_procured": total_kg,
            "total_spend_inr": round(total_inr, 2),
            "total_paid_escrow_inr": round(total_paid_inr, 2),
        },
        "orders": items,
    }


def _resolve_agent_record(db: Session, current_user: UserAccount) -> AreaAgent:
    agent = None
    if current_user.agent_id:
        agent = db.query(AreaAgent).filter(AreaAgent.id == current_user.agent_id).first()
    if agent is None and current_user.district:
        agent = db.query(AreaAgent).filter(AreaAgent.district.ilike(f"%{current_user.district}%")).first()
    if agent is None:
        raise HTTPException(status_code=404, detail="Area Agent profile not linked.")
    return agent


def _get_owned_assignment(db: Session, assignment_id: int, agent: AreaAgent) -> AgentAssignment:
    asg = db.query(AgentAssignment).filter(AgentAssignment.id == assignment_id).first()
    if asg is None:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if asg.agent_id != agent.id:
        raise HTTPException(status_code=403, detail="This farmer submission is assigned to another Area Agent.")
    return asg


@app.get("/api/account/agent/dashboard")
def get_agent_dashboard(
    current_user: UserAccount = Depends(_require_agent),
    db: Session = Depends(get_db),
):
    agent = _resolve_agent_record(db, current_user)
    assignments = (
        db.query(AgentAssignment)
        .filter(AgentAssignment.agent_id == agent.id)
        .order_by(AgentAssignment.id.desc())
        .all()
    )

    items = []
    counts = {"total": 0, "assigned": 0, "visit_scheduled": 0, "quality_checked": 0, "approved": 0}
    for asg in assignments:
        sub = db.query(FarmerSubmission).filter(FarmerSubmission.id == asg.submission_id).first()
        pool = db.query(VirtualPool).filter(VirtualPool.id == asg.pool_id).first()
        if sub is None:
            continue
        crop = CROPS_CATALOG.get(sub.crop_key, CROPS_CATALOG["potato"])
        shp = ensure_pool_shipment(db, pool) if pool else None
        payout = ensure_submission_payout(db, sub, pool) if pool else None
        counts["total"] += 1
        if asg.status in counts:
            counts[asg.status] += 1
        items.append(
            {
                "assignment_id": asg.id,
                "assignment_code": asg.assignment_code,
                "status": asg.status,
                "visit_scheduled_at": asg.visit_scheduled_at or "",
                "visit_notes": asg.visit_notes or "",
                "quality_grade": asg.quality_grade or "",
                "quality_notes": asg.quality_notes or "",
                "approved_at": asg.approved_at or "",
                "farmer": {
                    "tracking_code": sub.tracking_code,
                    "farmer_name": sub.farmer_name,
                    "phone": sub.phone,
                    "village": sub.village_input,
                    "district": sub.district_input,
                    "crop_key": sub.crop_key,
                    "crop_name_hi": crop["name_hi"],
                    "crop_name_en": crop["name_en"],
                    "crop_emoji": crop["emoji"],
                    "quantity_kg": sub.quantity_kg,
                    "expected_ready_date": sub.expected_ready_date,
                    "source": sub.source,
                },
                "pool": serialize_pool(pool) if pool else None,
                "shipment": serialize_shipment(shp) if shp else None,
                "payout": {
                    "net_payout_inr": payout.net_payout_inr,
                    "payout_status": payout.payout_status,
                }
                if payout
                else None,
            }
        )

    db.commit()
    return {
        "profile": serialize_user(current_user),
        "agent": serialize_agent(agent),
        "summary": counts,
        "assignments": items,
    }


@app.post("/api/agent/pools/{pool_id}/logistics")
def agent_update_pool_logistics(
    pool_id: int,
    payload: AgentLogisticsUpdateRequest,
    current_user: UserAccount = Depends(_require_agent),
    db: Session = Depends(get_db),
):
    """Area Agent updates live transport location, checkpoint time, delivery ETA, and triggers payouts on loading."""
    agent = _resolve_agent_record(db, current_user)
    pool = db.query(VirtualPool).filter(VirtualPool.id == pool_id).first()
    if pool is None:
        raise HTTPException(status_code=404, detail="Pool not found")
    if pool.cluster.agent_id != agent.id:
        raise HTTPException(status_code=403, detail="This pool is assigned to another Area Agent.")

    shp = ensure_pool_shipment(db, pool)
    cp_time = payload.checkpoint_time.strip() or _now_label()
    shp.current_stage = payload.current_stage
    shp.current_location = payload.current_location.strip()
    shp.last_checkpoint_time = cp_time
    if payload.expected_delivery_date.strip():
        shp.expected_delivery_date = payload.expected_delivery_date.strip()
    if payload.expected_payment_date.strip():
        shp.expected_payment_date = payload.expected_payment_date.strip()
    elif payload.current_stage == "loading_completed":
        shp.expected_payment_date = date.today().isoformat()

    try:
        checkpoints = json.loads(shp.checkpoints_json or "[]")
    except Exception:
        checkpoints = []
    checkpoints.append(
        {
            "time": cp_time,
            "location": shp.current_location,
            "stage": shp.current_stage,
            "note": payload.note.strip() or shp.current_stage.replace("_", " ").title(),
        }
    )
    shp.checkpoints_json = json.dumps(checkpoints, ensure_ascii=False)

    paid_released = distribute_pool_payouts(db, pool)
    db.commit()
    return {
        "success": True,
        "shipment": serialize_shipment(shp),
        "payouts_released_count": paid_released,
    }


@app.post("/api/agent/assignments/{assignment_id}/schedule-visit")
def agent_schedule_visit(
    assignment_id: int,
    payload: AgentVisitScheduleRequest,
    current_user: UserAccount = Depends(_require_agent),
    db: Session = Depends(get_db),
):
    agent = _resolve_agent_record(db, current_user)
    asg = _get_owned_assignment(db, assignment_id, agent)
    asg.visit_scheduled_at = payload.visit_datetime.strip()
    asg.visit_notes = payload.notes.strip()
    asg.status = "visit_scheduled"
    asg.next_step_hi = f"{agent.name_hi} ने {asg.visit_scheduled_at} को खेत/संग्रह केंद्र विज़िट का समय तय किया है।"
    asg.next_step_en = f"{agent.name_en} scheduled farm/hub visit for {asg.visit_scheduled_at}."
    db.commit()
    return {"success": True, "status": asg.status, "visit_scheduled_at": asg.visit_scheduled_at}


@app.post("/api/agent/assignments/{assignment_id}/quality-check")
def agent_quality_check(
    assignment_id: int,
    payload: AgentQualityCheckRequest,
    current_user: UserAccount = Depends(_require_agent),
    db: Session = Depends(get_db),
):
    agent = _resolve_agent_record(db, current_user)
    asg = _get_owned_assignment(db, assignment_id, agent)
    asg.quality_grade = payload.quality_grade
    asg.quality_notes = payload.notes.strip()
    asg.status = "quality_checked"

    # Reflect quality grade on the virtual pool for corporate buyer confidence
    pool = db.query(VirtualPool).filter(VirtualPool.id == asg.pool_id).first()
    if pool:
        pool.quality_status = (
            "verified_organic" if payload.quality_grade == "verified_organic" else "verified_grade_a"
        )
    db.commit()
    return {"success": True, "status": asg.status, "quality_grade": asg.quality_grade}


@app.post("/api/agent/assignments/{assignment_id}/approve")
def agent_approve_assignment(
    assignment_id: int,
    payload: AgentApproveRequest,
    current_user: UserAccount = Depends(_require_agent),
    db: Session = Depends(get_db),
):
    agent = _resolve_agent_record(db, current_user)
    asg = _get_owned_assignment(db, assignment_id, agent)
    if asg.status not in {"quality_checked", "visit_scheduled", "approved"}:
        raise HTTPException(
            status_code=400,
            detail="Please complete visit scheduling and quality check before final approval.",
        )

    was_already_approved = asg.status == "approved"
    asg.status = "approved"
    asg.approved_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if payload.notes.strip():
        asg.quality_notes = f"{asg.quality_notes} | Approval: {payload.notes.strip()}".strip(" |")

    if not was_already_approved:
        agent.verified_lots_count = (agent.verified_lots_count or 0) + 1

    pool = db.query(VirtualPool).filter(VirtualPool.id == asg.pool_id).first()
    if pool and pool.status == "open" and pool.current_quantity_kg >= int(pool.target_quantity_kg * 0.5):
        pool.status = "ready_for_sale"

    db.commit()
    return {"success": True, "status": asg.status, "approved_at": asg.approved_at}


@app.post("/api/farmers/crops")
def submit_farmer_crop(
    payload: FarmerCropCreate,
    db: Session = Depends(get_db),
    current_user: Optional[UserAccount] = Depends(get_optional_user),
):
    if current_user and current_user.role in {"buyer", "agent"}:
        raise HTTPException(
            status_code=403,
            detail="Only Farmer accounts or guests can submit farmer crops.",
        )
    return process_farmer_crop_submission(
        db=db,
        farmer_name=payload.farmer_name,
        phone=payload.phone,
        village=payload.village,
        district=payload.district,
        crop_type=payload.crop_type,
        quantity_kg=payload.quantity_kg,
        expected_ready_date=payload.expected_ready_date,
        source=payload.source,
        user_id=current_user.id if current_user else None,
    )


@app.get("/api/pools")
def list_virtual_pools(
    crop_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    scope: str = Query("all"),
    db: Session = Depends(get_db),
    current_user: Optional[UserAccount] = Depends(get_optional_user),
):
    target_district = (district or (current_user.district if current_user else "") or "").strip()
    if target_district:
        v_hint = current_user.village if current_user else ""
        s_hint = current_user.state if current_user else "India"
        ensure_district_ecosystem(db, v_hint, target_district, s_hint)

    query = db.query(VirtualPool).order_by(VirtualPool.id.desc())
    if crop_type and crop_type != "all":
        query = query.filter(VirtualPool.crop_key == crop_type.lower())
    if status and status != "all":
        query = query.filter(VirtualPool.status == status)
    pools = query.all()

    serialized = []
    td_lower = target_district.lower()
    for p in pools:
        item = serialize_pool(p)
        is_local = bool(
            td_lower
            and (
                td_lower in item["district_en"].lower()
                or td_lower in item["village_name_en"].lower()
            )
        )
        item["is_local_match"] = is_local
        serialized.append(item)

    if td_lower:
        serialized.sort(key=lambda x: (not x["is_local_match"], -x["id"]))
        if scope == "local":
            local_only = [x for x in serialized if x["is_local_match"]]
            if local_only:
                serialized = local_only

    return {"pools": serialized, "matched_district": target_district}


@app.get("/api/agents")
def list_area_agents(
    district: Optional[str] = Query(None),
    scope: str = Query("all"),
    db: Session = Depends(get_db),
    current_user: Optional[UserAccount] = Depends(get_optional_user),
):
    target_district = (district or (current_user.district if current_user else "") or "").strip()
    if target_district:
        v_hint = current_user.village if current_user else ""
        s_hint = current_user.state if current_user else "India"
        ensure_district_ecosystem(db, v_hint, target_district, s_hint)

    agents = db.query(AreaAgent).all()
    td_lower = target_district.lower()
    serialized = []
    for a in agents:
        item = serialize_agent(a)
        is_local = bool(
            td_lower
            and (
                td_lower in item["district"].lower()
                or td_lower in item["zone_name_en"].lower()
            )
        )
        item["is_local_match"] = is_local
        serialized.append(item)

    if td_lower:
        serialized.sort(key=lambda x: (not x["is_local_match"], x["id"]))
        if scope == "local":
            local_only = [x for x in serialized if x["is_local_match"]]
            if local_only:
                serialized = local_only

    return {"agents": serialized, "matched_district": target_district}


@app.get("/api/buyer/lots")
def list_buyer_lots(
    crop_type: Optional[str] = Query(None),
    region: Optional[str] = Query(None),
    quality_status: Optional[str] = Query(None),
    min_qty: int = Query(0, ge=0),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _buyer_user: UserAccount = Depends(_require_buyer),
):
    """Corporate B2B endpoint: returns pooled lots only, strictly hiding individual farmer PII."""
    pools = db.query(VirtualPool).order_by(VirtualPool.current_quantity_kg.desc()).all()
    serialized = [serialize_pool(p) for p in pools]

    filtered = []
    for lot in serialized:
        if crop_type and crop_type != "all" and lot["crop_key"] != crop_type:
            continue
        if quality_status and quality_status != "all" and lot["quality_status"] != quality_status:
            continue
        if lot["current_quantity_kg"] < min_qty:
            continue
        if region and region != "all":
            region_hay = f"{lot['state_en']} {lot['district_en']} {lot['village_name_en']}".lower()
            if region.lower() not in region_hay:
                continue
        if search:
            q = search.strip().lower()
            search_hay = (
                f"{lot['pool_code']} {lot['crop_name_en']} {lot['crop_name_hi']} "
                f"{lot['village_name_en']} {lot['village_name_hi']} {lot['district_en']} {lot['state_en']}"
            ).lower()
            if q not in search_hay:
                continue
        filtered.append(lot)

    return {"lots": filtered, "total": len(filtered)}


@app.post("/api/buyer/orders")
def create_buyer_order(
    payload: BuyerOrderCreate,
    db: Session = Depends(get_db),
    buyer_user: UserAccount = Depends(_require_buyer),
):
    try:
        return place_buyer_order(
            db=db,
            pool_id=payload.pool_id,
            buyer_company=payload.buyer_company,
            contact_person=payload.contact_person,
            buyer_phone=payload.buyer_phone,
            buyer_email=payload.buyer_email,
            ordered_kg=payload.ordered_kg,
            delivery_city=payload.delivery_city,
            notes=payload.notes,
            user_id=buyer_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/buyer/orders/{order_code}/pay-milestone")
def pay_buyer_order_milestone(
    order_code: str,
    current_user: UserAccount = Depends(_require_buyer),
    db: Session = Depends(get_db),
):
    """Buyer pays +30% after loading (to 80%) and final +20% after delivery (to 100%) to KhetSetu Escrow."""
    order = db.query(BuyerOrder).filter(BuyerOrder.order_code == order_code).first()
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.user_id and order.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized for this order")

    pool = order.pool
    shp = ensure_pool_shipment(db, pool)
    now_lbl = _now_label()

    if order.payment_stage == "50_percent_paid":
        if shp.current_stage not in {"loading_completed", "in_transit", "out_for_delivery", "delivered"}:
            raise HTTPException(
                status_code=400,
                detail="Loading must be completed by the Area Agent before paying the 30% loading installment.",
            )
        order.amount_paid_inr = round(order.total_amount_inr * 0.80, 2)
        order.payment_stage = "80_percent_paid"
        order.paid_30_at = now_lbl
        order.status = "dispatched"
    elif order.payment_stage == "80_percent_paid":
        if shp.current_stage != "delivered":
            raise HTTPException(
                status_code=400,
                detail="Shipment must be marked Delivered before paying the final 20% installment.",
            )
        order.amount_paid_inr = round(order.total_amount_inr, 2)
        order.payment_stage = "100_percent_paid"
        order.paid_20_at = now_lbl
        order.status = "completed"
    else:
        raise HTTPException(status_code=400, detail="Order is already 100% paid.")

    distributed = distribute_pool_payouts(db, pool)
    db.commit()
    db.refresh(order)
    return {
        "success": True,
        "order_code": order.order_code,
        "payment_stage": order.payment_stage,
        "amount_paid_inr": order.amount_paid_inr,
        "total_amount_inr": order.total_amount_inr,
        "farmers_distributed_count": distributed,
    }


@app.get("/api/buyer/orders")
def list_buyer_orders(
    db: Session = Depends(get_db),
    _buyer_user: UserAccount = Depends(_require_buyer),
):
    orders = db.query(BuyerOrder).order_by(BuyerOrder.id.desc()).limit(20).all()
    results = []
    for o in orders:
        pool = o.pool
        crop = CROPS_CATALOG.get(pool.crop_key, CROPS_CATALOG["potato"])
        results.append(
            {
                "order_code": o.order_code,
                "pool_code": pool.pool_code,
                "crop_name_hi": crop["name_hi"],
                "crop_name_en": crop["name_en"],
                "crop_emoji": crop["emoji"],
                "buyer_company": o.buyer_company,
                "ordered_kg": o.ordered_kg,
                "agreed_price_per_kg": o.agreed_price_per_kg,
                "total_amount_inr": o.total_amount_inr,
                "delivery_city": o.delivery_city,
                "status": o.status,
                "created_at": o.created_at.isoformat() if o.created_at else "",
            }
        )
    return {"orders": results}


@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request, db: Session = Depends(get_db)):
    """Twilio-ready WhatsApp Business API webhook.

    Supports both:
    1) Standard Twilio `application/x-www-form-urlencoded` payloads (`From`, `Body`, `ProfileName`) -> returns TwiML XML
    2) JSON payloads (`from`, `body`, `profile_name`, `village`, `lang`) -> returns structured JSON for web demo
    """
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        data = await request.json()
        sender = str(data.get("from", "whatsapp:+919800000001"))
        body = str(data.get("body", ""))
        profile_name = str(data.get("profile_name", "किसान साथी"))
        default_village = str(data.get("village", ""))
        result = handle_whatsapp_message(db, sender, body, profile_name, default_village)
        return JSONResponse(content=result)

    form = await request.form()
    sender = str(form.get("From", "whatsapp:+919800000001"))
    body = str(form.get("Body", ""))
    profile_name = str(form.get("ProfileName", "Kisan"))
    result = handle_whatsapp_message(db, sender, body, profile_name)
    twiml_message = escape(f"{result['reply_hi']}\n\n---\n{result['reply_en']}")
    twiml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{twiml_message}</Message></Response>'
    return Response(content=twiml, media_type="application/xml")


# -------------------- Static Frontend Serving --------------------
if (FRONTEND_DIR / "css").exists():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
if (FRONTEND_DIR / "js").exists():
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")


@app.get("/")
def serve_home():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return {"message": "KhetSetu API running. Frontend index.html not found yet."}
    return FileResponse(str(index_path))
