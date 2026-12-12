"""SQLAlchemy ORM models for the KhetSetu B2B Crop Pooling Platform."""

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from database import Base


def utcnow():
    return datetime.now(timezone.utc)


class UserAccount(Base):
    """Registered Farmer or Corporate Buyer account with Gmail/Mobile login & saved location."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    user_code = Column(String(32), unique=True, nullable=False)
    role = Column(String(24), nullable=False, default="farmer")  # farmer | buyer | agent
    full_name = Column(String(120), nullable=False)
    email = Column(String(140), unique=True, nullable=True, index=True)
    phone = Column(String(24), unique=True, nullable=True, index=True)
    password_hash = Column(String(256), nullable=False)
    company_name = Column(String(160), default="")
    agent_id = Column(Integer, ForeignKey("area_agents.id"), nullable=True)
    village = Column(String(120), default="")
    district = Column(String(120), default="")
    state = Column(String(100), default="")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    address_label = Column(String(255), default="")
    bank_account_holder = Column(String(120), default="")
    bank_name = Column(String(120), default="")
    bank_account_number = Column(String(40), default="")
    bank_ifsc = Column(String(24), default="")
    bank_upi = Column(String(80), default="")
    created_at = Column(DateTime, default=utcnow)


class AreaAgent(Base):
    """Local KhetSetu Area Agent assigned to one or more village clusters."""

    __tablename__ = "area_agents"

    id = Column(Integer, primary_key=True, index=True)
    agent_code = Column(String(32), unique=True, nullable=False)
    name_en = Column(String(120), nullable=False)
    name_hi = Column(String(120), nullable=False)
    phone = Column(String(24), nullable=False)
    whatsapp_number = Column(String(24), nullable=False)
    avatar_initials = Column(String(8), nullable=False)
    avatar_color = Column(String(16), nullable=False, default="#1B7A43")
    zone_name_en = Column(String(120), nullable=False)
    zone_name_hi = Column(String(120), nullable=False)
    district = Column(String(80), nullable=False)
    experience_years = Column(Integer, default=4)
    rating = Column(Float, default=4.8)
    verified_lots_count = Column(Integer, default=24)

    clusters = relationship("VillageCluster", back_populates="agent")


class VillageCluster(Base):
    """Geographic rural cluster grouping nearby villages under one Area Agent."""

    __tablename__ = "village_clusters"

    id = Column(Integer, primary_key=True, index=True)
    cluster_code = Column(String(32), unique=True, nullable=False)
    village_name_en = Column(String(120), nullable=False)
    village_name_hi = Column(String(120), nullable=False)
    district_en = Column(String(100), nullable=False)
    district_hi = Column(String(100), nullable=False)
    state_en = Column(String(80), nullable=False)
    state_hi = Column(String(80), nullable=False)
    keywords = Column(Text, nullable=False, default="")
    agent_id = Column(Integer, ForeignKey("area_agents.id"), nullable=False)

    agent = relationship("AreaAgent", back_populates="clusters")
    pools = relationship("VirtualPool", back_populates="cluster")


class VirtualPool(Base):
    """Aggregated village-level bulk lot. Never exposes individual farmer identities."""

    __tablename__ = "virtual_pools"

    id = Column(Integer, primary_key=True, index=True)
    pool_code = Column(String(32), unique=True, nullable=False, index=True)
    crop_key = Column(String(40), nullable=False, index=True)
    cluster_id = Column(Integer, ForeignKey("village_clusters.id"), nullable=False)
    target_quantity_kg = Column(Integer, nullable=False, default=5000)
    current_quantity_kg = Column(Integer, nullable=False, default=0)
    farmer_count = Column(Integer, nullable=False, default=0)
    quality_status = Column(String(32), nullable=False, default="pending_check")
    price_per_kg_inr = Column(Float, nullable=False)
    expected_ready_date = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="open")
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    cluster = relationship("VillageCluster", back_populates="pools")
    orders = relationship("BuyerOrder", back_populates="pool")


class FarmerSubmission(Base):
    """Strictly private individual farmer crop submission (hidden from public/buyers)."""

    __tablename__ = "farmer_submissions"

    id = Column(Integer, primary_key=True, index=True)
    tracking_code = Column(String(32), unique=True, nullable=False)
    farmer_name = Column(String(120), nullable=False)
    phone = Column(String(24), nullable=False)
    village_input = Column(String(120), nullable=False)
    district_input = Column(String(120), nullable=False)
    cluster_id = Column(Integer, ForeignKey("village_clusters.id"), nullable=False)
    crop_key = Column(String(40), nullable=False)
    quantity_kg = Column(Integer, nullable=False)
    expected_ready_date = Column(String(32), nullable=False)
    source = Column(String(24), nullable=False, default="web")
    pool_id = Column(Integer, ForeignKey("virtual_pools.id"), nullable=False)
    agent_id = Column(Integer, ForeignKey("area_agents.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utcnow)


class AgentAssignment(Base):
    """Automatic assignment of a local Area Agent to a farmer submission."""

    __tablename__ = "agent_assignments"

    id = Column(Integer, primary_key=True, index=True)
    assignment_code = Column(String(32), unique=True, nullable=False)
    submission_id = Column(Integer, ForeignKey("farmer_submissions.id"), nullable=False)
    agent_id = Column(Integer, ForeignKey("area_agents.id"), nullable=False)
    pool_id = Column(Integer, ForeignKey("virtual_pools.id"), nullable=False)
    status = Column(String(32), nullable=False, default="assigned")  # assigned | visit_scheduled | quality_checked | approved
    visit_scheduled_at = Column(String(64), default="")
    visit_notes = Column(Text, default="")
    quality_grade = Column(String(40), default="")
    quality_notes = Column(Text, default="")
    approved_at = Column(String(64), default="")
    next_step_hi = Column(Text, nullable=False)
    next_step_en = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utcnow)


class BuyerOrder(Base):
    """Corporate B2B bulk order placed against a pooled lot."""

    __tablename__ = "buyer_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_code = Column(String(32), unique=True, nullable=False)
    pool_id = Column(Integer, ForeignKey("virtual_pools.id"), nullable=False)
    buyer_company = Column(String(160), nullable=False)
    contact_person = Column(String(120), nullable=False)
    buyer_phone = Column(String(24), nullable=False)
    buyer_email = Column(String(120), nullable=False)
    ordered_kg = Column(Integer, nullable=False)
    agreed_price_per_kg = Column(Float, nullable=False)
    total_amount_inr = Column(Float, nullable=False)
    delivery_city = Column(String(120), nullable=False)
    notes = Column(Text, default="")
    status = Column(String(32), nullable=False, default="confirmed")
    amount_paid_inr = Column(Float, nullable=False, default=0.0)
    payment_stage = Column(String(32), nullable=False, default="50_percent_paid")
    paid_50_at = Column(String(64), default="")
    paid_30_at = Column(String(64), default="")
    paid_20_at = Column(String(64), default="")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=utcnow)

    pool = relationship("VirtualPool", back_populates="orders")


class WhatsAppSession(Base):
    """Conversational state for multi-turn WhatsApp Bot crop registration."""

    __tablename__ = "whatsapp_sessions"

    phone_number = Column(String(40), primary_key=True)
    state = Column(String(32), nullable=False, default="idle")
    pending_crop_key = Column(String(40), default="")
    pending_qty_kg = Column(Integer, default=0)
    last_message = Column(Text, default="")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class OtpVerification(Base):
    """6-digit OTP storage for registration verification via Mobile or Gmail."""

    __tablename__ = "otp_verifications"

    id = Column(Integer, primary_key=True, index=True)
    target = Column(String(140), index=True, nullable=False)
    channel = Column(String(24), nullable=False, default="phone")  # phone | email
    otp_hash = Column(String(128), nullable=False)
    expires_at_ts = Column(Integer, nullable=False)
    verified = Column(Integer, nullable=False, default=0)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=utcnow)


class PoolShipment(Base):
    """Live transport location, checkpoint timestamps, and expected delivery/payment dates per pool."""

    __tablename__ = "pool_shipments"

    id = Column(Integer, primary_key=True, index=True)
    pool_id = Column(Integer, ForeignKey("virtual_pools.id"), unique=True, nullable=False)
    current_stage = Column(String(40), nullable=False, default="ready_for_loading")
    current_location = Column(String(180), nullable=False, default="")
    last_checkpoint_time = Column(String(64), nullable=False, default="")
    expected_delivery_date = Column(String(64), nullable=False, default="")
    expected_payment_date = Column(String(64), nullable=False, default="")
    checkpoints_json = Column(Text, nullable=False, default="[]")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class FarmerPayout(Base):
    """Proportional payout per farmer submission distributed from KhetSetu escrow after loading."""

    __tablename__ = "farmer_payouts"

    id = Column(Integer, primary_key=True, index=True)
    payout_code = Column(String(32), unique=True, nullable=False)
    submission_id = Column(Integer, ForeignKey("farmer_submissions.id"), unique=True, nullable=False)
    pool_id = Column(Integer, ForeignKey("virtual_pools.id"), nullable=False)
    quantity_kg = Column(Integer, nullable=False)
    gross_inr = Column(Float, nullable=False)
    transport_charge_inr = Column(Float, nullable=False)
    service_fee_inr = Column(Float, nullable=False)
    net_payout_inr = Column(Float, nullable=False)
    payout_status = Column(String(32), nullable=False, default="pending_loading")
    expected_payment_date = Column(String(64), default="")
    paid_at = Column(String(64), default="")
    tx_ref = Column(String(40), default="")
    created_at = Column(DateTime, default=utcnow)
