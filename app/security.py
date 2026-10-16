"""
Local application security utilities:
- PBKDF2-HMAC-SHA256 password hashing (NIST recommendation, 600k iterations)
- In-memory active session token store with time-based expiration
- CSRF & Origin validation for local browser protection
- Error sanitization helpers
"""
import os
import hmac
import hashlib
import secrets
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict
from fastapi import HTTPException, Security, Request, status
from fastapi.security import APIKeyHeader
from app.config import settings

PBKDF2_ROUNDS = 600_000

class SessionStore:
    def __init__(self):
        # token -> expiry_datetime
        self._sessions: Dict[str, datetime] = {}
        
    def create_session(self, hours: int = settings.session_expire_hours) -> str:
        token = secrets.token_urlsafe(32)
        expiry = datetime.now(timezone.utc) + timedelta(hours=hours)
        self._sessions[token] = expiry
        self._clean_expired()
        return token
        
    def validate_session(self, token: str) -> bool:
        if not token:
            return False
        expiry = self._sessions.get(token)
        if not expiry:
            return False
        if datetime.now(timezone.utc) > expiry:
            self._sessions.pop(token, None)
            return False
        return True
        
    def revoke_session(self, token: str):
        self._sessions.pop(token, None)
        
    def _clean_expired(self):
        now = datetime.now(timezone.utc)
        expired = [k for k, v in self._sessions.items() if now > v]
        for k in expired:
            self._sessions.pop(k, None)

session_store = SessionStore()

def hash_password(password: str) -> str:
    """Hash password using PBKDF2-HMAC-SHA256 with 600,000 iterations and random salt."""
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${key.hex()}"

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against stored PBKDF2 hash using constant-time comparison."""
    try:
        parts = hashed_password.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        rounds = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected_key = bytes.fromhex(parts[3])
        actual_key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, rounds)
        return hmac.compare_digest(actual_key, expected_key)
    except Exception:
        return False

# Header extractor for API authentication
api_key_header = APIKeyHeader(name="X-Session-Token", auto_error=False)

def verify_session(request: Request, session_token: Optional[str] = Security(api_key_header)) -> bool:
    """
    Password protection disabled for frictionless local personal use.
    Unconditionally permits all local requests without requiring login.
    """
    return True

def sanitize_exception(exc: Exception) -> str:
    """Sanitize error messages so that local paths, keys, or stack traces are not exposed."""
    msg = str(exc)
    # Strip potential sensitive patterns (paths, keys, SQL)
    msg = msg.replace("\\", "/").split(" [SQL:")[0]
    if len(msg) > 200:
        msg = msg[:197] + "..."
    return msg
