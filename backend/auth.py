"""Authentication & token utilities for KhetSetu (Gmail/Email + Mobile login)."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional

from fastapi import Depends, HTTPException, Header
from sqlalchemy.orm import Session

from database import get_db
from models import UserAccount

SECRET_KEY = os.getenv("KHETSETU_SECRET_KEY", "khetsetu-local-dev-secret-key-2026")
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        salt, expected = stored_hash.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(digest, expected)


def create_access_token(user_id: int, role: str) -> str:
    """Create a signed compact HMAC bearer token."""
    payload = {"uid": user_id, "role": role, "exp": int(time.time()) + TOKEN_TTL_SECONDS}
    encoded = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8").rstrip("=")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), encoded.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{encoded}.{sig}"


def decode_access_token(token: str) -> Optional[dict]:
    """Validate signature and expiry of a bearer token."""
    try:
        encoded, sig = token.split(".", 1)
        expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), encoded.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def serialize_user(user: UserAccount) -> dict:
    """Serialize full personal account info (for the logged-in user's own session & auto-fill)."""
    return {
        "id": user.id,
        "user_code": user.user_code,
        "role": user.role,
        "full_name": user.full_name,
        "email": user.email or "",
        "phone": user.phone or "",
        "company_name": user.company_name or "",
        "agent_id": user.agent_id,
        "village": user.village or "",
        "district": user.district or "",
        "state": user.state or "",
        "latitude": user.latitude,
        "longitude": user.longitude,
        "address_label": user.address_label or "",
        "bank_details": {
            "saved": bool(user.bank_account_number and user.bank_ifsc),
            "account_holder_name": user.bank_account_holder or "",
            "bank_name": user.bank_name or "",
            "account_number_masked": (
                f"XXXX-{user.bank_account_number[-4:]}" if user.bank_account_number else ""
            ),
            "ifsc_code": user.bank_ifsc or "",
            "upi_id": user.bank_upi or "",
        },
    }


def _extract_user_from_header(authorization: Optional[str], db: Session) -> Optional[UserAccount]:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    payload = decode_access_token(parts[1].strip())
    if not payload:
        return None
    return db.query(UserAccount).filter(UserAccount.id == payload.get("uid")).first()


def get_optional_user(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> Optional[UserAccount]:
    return _extract_user_from_header(authorization, db)


def get_current_user(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> UserAccount:
    user = _extract_user_from_header(authorization, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required. Please log in.")
    return user
