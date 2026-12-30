import hashlib
import hmac
import logging
import os
import secrets
import time

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field, field_validator

import store
from notify import PHONE_RE, SmsSender, mask_phone, normalize_phone

log = logging.getLogger("agri.auth")

OTP_TTL_S = 300
OTP_MAX_ATTEMPTS = 5
OTP_MAX_REQUESTS = 3
OTP_WINDOW_S = 600
SESSION_TTL_S = 30 * 24 * 3600

SECRET = os.getenv("AUTH_SECRET")
if not SECRET:
    log.warning("AUTH_SECRET is not set; using an insecure development secret")
    SECRET = "dev-only-secret-change-me"


def _hash_code(phone: str, code: str) -> str:
    return hmac.new(SECRET.encode(), f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class PhoneIn(BaseModel):
    phone: str = Field(max_length=20)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value: str) -> str:
        cleaned = normalize_phone(value)
        if not PHONE_RE.match(cleaned):
            raise ValueError("Phone must be a Rwandan mobile number like 0788123456")
        return cleaned


class VerifyIn(PhoneIn):
    code: str = Field(pattern=r"^\d{6}$")


class UserOut(BaseModel):
    id: str
    phone_masked: str


class TokenOut(BaseModel):
    token: str
    user: UserOut


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.startswith("Bearer "):
        return authorization[7:].strip() or None
    return None


def current_user(authorization: str | None = Header(default=None)) -> dict:
    """FastAPI dependency: returns {'id', 'phone'} or raises 401."""
    token = _bearer(authorization)
    if token is None:
        raise HTTPException(status_code=401, detail="Login required")
    user = store.get_session_user(_hash_token(token), time.time())
    if user is None:
        raise HTTPException(status_code=401, detail="Session expired, please log in again")
    return user


def make_auth_router(sms: SmsSender) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["auth"])

    @router.post("/auth/request-otp", status_code=202)
    async def request_otp(body: PhoneIn) -> dict:
        now = time.time()
        if store.count_recent_otp_requests(body.phone, now - OTP_WINDOW_S) >= OTP_MAX_REQUESTS:
            raise HTTPException(
                status_code=429, detail="Too many codes requested. Try again in a few minutes."
            )
        code = f"{secrets.randbelow(1_000_000):06d}"
        store.save_otp(body.phone, _hash_code(body.phone, code), now + OTP_TTL_S, now)
        try:
            # Kinyarwanda text: have a native speaker review it.
            await sms.send(
                body.phone, f"Kode yawe yo kwinjira ni {code}. Irarangira mu minota 5."
            )
        except Exception:  # noqa: BLE001
            log.exception("Could not send login code")
            raise HTTPException(status_code=502, detail="Could not send the code. Try again.")
        return {"sent": True, "expires_in": OTP_TTL_S}

    @router.post("/auth/verify", response_model=TokenOut)
    def verify(body: VerifyIn) -> TokenOut:
        now = time.time()
        record = store.consume_otp_attempt(body.phone)
        invalid = HTTPException(status_code=400, detail="Invalid or expired code")
        if record is None or record["expires_at"] < now or record["attempts"] > OTP_MAX_ATTEMPTS:
            raise invalid
        if not hmac.compare_digest(record["code_hash"], _hash_code(body.phone, body.code)):
            raise invalid

        store.delete_otp(body.phone)
        user = store.get_or_create_user(body.phone)
        token = secrets.token_urlsafe(32)
        store.create_session(_hash_token(token), user["id"], now + SESSION_TTL_S, now)
        return TokenOut(
            token=token, user=UserOut(id=user["id"], phone_masked=mask_phone(user["phone"]) or "")
        )

    @router.get("/auth/me", response_model=UserOut)
    def me(authorization: str | None = Header(default=None)) -> UserOut:
        user = current_user(authorization)
        return UserOut(id=user["id"], phone_masked=mask_phone(user["phone"]) or "")

    @router.post("/auth/logout", status_code=204)
    def logout(authorization: str | None = Header(default=None)) -> None:
        token = _bearer(authorization)
        if token:
            store.delete_session(_hash_token(token))

    return router