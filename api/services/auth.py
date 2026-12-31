import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Callable, Optional, Tuple
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import settings
from api.database import get_db
from api.models import Company, DEFAULT_COMPANY_ID, Employee

VALID_AUTH_ROLES = ("employee", "hr_reviewer", "hr_leadership", "admin")

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    id: str
    name: str
    email: str
    department: str
    role: str
    auth_role: str
    company_id: str = DEFAULT_COMPANY_ID
    company_name: str = "ACME Corp"


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256."""
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt_hex),
        100_000,
    )
    return f"pbkdf2_sha256${salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: Optional[str]) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    if not stored_hash:
        return False
    try:
        scheme, salt_hex, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        computed = hash_password(password, salt=salt_hex).split("$", 2)[2]
        return hmac.compare_digest(computed, expected_hex)
    except Exception:
        return False


def create_access_token(user: CurrentUser, expires_minutes: Optional[int] = None) -> str:
    """Create an RFC 7519 HS256 JWT token carrying user identity and role."""
    now = int(time.time())
    ttl = (expires_minutes or settings.JWT_EXPIRE_MINUTES) * 60
    header = {"alg": settings.JWT_ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": user.id,
        "email": user.email,
        "name": user.name,
        "department": user.department,
        "auth_role": user.auth_role,
        "company_id": user.company_id,
        "company_name": user.company_name,
        "iat": now,
        "exp": now + ttl,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(settings.JWT_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    """Decode and validate an HS256 JWT token."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        header_b64, payload_b64, sig_b64 = parts
        header = json.loads(_b64url_decode(header_b64))
        if header.get("alg") != settings.JWT_ALGORITHM:
            raise ValueError("Invalid token algorithm")

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.JWT_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid token signature")

        payload = json.loads(_b64url_decode(payload_b64))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        if not payload.get("sub") or payload.get("auth_role") not in VALID_AUTH_ROLES:
            raise ValueError("Invalid claims")
        return payload
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def resolve_user_from_token(token: str, db: AsyncSession) -> CurrentUser:
    """Validate token and load the corresponding Employee record from PostgreSQL."""
    payload = decode_access_token(token)
    user_id = payload["sub"]
    stmt = select(Employee).where(Employee.id == user_id)
    res = await db.execute(stmt)
    emp = res.scalar_one_or_none()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    auth_role = emp.auth_role if emp.auth_role in VALID_AUTH_ROLES else "employee"
    company_id = getattr(emp, "company_id", None) or DEFAULT_COMPANY_ID
    comp_res = await db.execute(select(Company).where(Company.id == company_id))
    comp = comp_res.scalar_one_or_none()
    return CurrentUser(
        id=emp.id,
        name=emp.name,
        email=emp.email,
        department=emp.department,
        role=emp.role,
        auth_role=auth_role,
        company_id=company_id,
        company_name=comp.name if comp else "Company Workspace",
    )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a Bearer JWT token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return await resolve_user_from_token(credentials.credentials, db)


def require_role(*allowed_roles: str) -> Callable:
    """
    FastAPI dependency factory enforcing RBAC server-side on every route.
    Allowed roles: 'employee', 'hr_reviewer', 'hr_leadership'.
    """
    invalid = [r for r in allowed_roles if r not in VALID_AUTH_ROLES]
    if invalid:
        raise ValueError(f"Unknown auth roles: {invalid}")

    async def _role_guard(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if current_user.auth_role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied for role '{current_user.auth_role}'. "
                    f"Required role(s): {', '.join(allowed_roles)}."
                ),
            )
        return current_user

    return _role_guard


def create_password_reset_token(user_id: str, email: str, expires_minutes: int = 15) -> str:
    """Create a short-lived HS256 token scoped strictly to password resets."""
    now = int(time.time())
    header = {"alg": settings.JWT_ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": user_id,
        "email": email.strip().lower(),
        "purpose": "password_reset",
        "iat": now,
        "exp": now + (expires_minutes * 60),
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(settings.JWT_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode_password_reset_token(token: str) -> dict:
    """Validate and decode a password reset token."""
    try:
        parts = (token or "").split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        header_b64, payload_b64, sig_b64 = parts
        header = json.loads(_b64url_decode(header_b64))
        if header.get("alg") != settings.JWT_ALGORITHM:
            raise ValueError("Invalid token algorithm")
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.JWT_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected_sig, _b64url_decode(sig_b64)):
            raise ValueError("Invalid token signature")
        payload = json.loads(_b64url_decode(payload_b64))
        if payload.get("purpose") != "password_reset":
            raise ValueError("Invalid token purpose")
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Reset link has expired")
        if not payload.get("sub") or not payload.get("email"):
            raise ValueError("Missing reset claims")
        return payload
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid or expired password reset token: {exc}",
        )
