import base64
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import hashlib
import hmac
import os
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from jwt import PyJWKClient

from app.config import Settings, get_settings
from app.models import UserContext


_PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-SHA256 with a random salt."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-SHA256 hash."""
    try:
        scheme, iter_str, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iter_str))
        return hmac.compare_digest(candidate, expected)
    except Exception:
        return False


def create_access_token(user: UserContext, settings: Settings) -> str:
    """Sign a stateless OAuth2 Bearer JWT for the authenticated user."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def _decode_jwt_token(token: str, settings: Settings) -> UserContext:
    """Validate an application-issued HS256 JWT and return UserContext."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_exp": True},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
        ) from exc

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject identifier.",
        )
    role_val = str(payload.get("role", "user")).lower()
    role = "admin" if role_val == "admin" else "user"
    return UserContext(
        id=str(user_id),
        name=str(payload.get("name") or "ClipStream User"),
        email=payload.get("email"),
        role=role,
    )


@lru_cache()
def _get_jwk_client(tenant_id: str) -> PyJWKClient:
    jwks_url = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
    return PyJWKClient(jwks_url, cache_keys=True)


def _decode_entra_token(token: str, settings: Settings) -> UserContext:
    """Validate an Entra ID JWT access token and map claims to UserContext."""
    if not settings.AZURE_ENTRA_TENANT_ID or not settings.AZURE_ENTRA_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Entra ID settings are not configured on the server.",
        )
    try:
        jwk_client = _get_jwk_client(settings.AZURE_ENTRA_TENANT_ID)
        signing_key = jwk_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=[
                settings.AZURE_ENTRA_CLIENT_ID,
                f"api://{settings.AZURE_ENTRA_CLIENT_ID}",
            ],
            options={"verify_exp": True},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc

    user_id = payload.get("oid") or payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user identifier.",
        )

    name = (
        payload.get("name")
        or payload.get("preferred_username")
        or payload.get("email")
        or "ClipStream User"
    )
    email = payload.get("preferred_username") or payload.get("email")
    roles = payload.get("roles") or []
    role = "admin" if any(str(r).lower() == "admin" for r in roles) else "user"

    return UserContext(id=str(user_id), name=str(name), email=email, role=role)


async def get_optional_user(
    authorization: Optional[str] = Header(default=None),
    x_dev_user: Optional[str] = Header(default=None),
    x_dev_name: Optional[str] = Header(default=None),
    x_dev_role: Optional[str] = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> Optional[UserContext]:
    """Return authenticated UserContext or None for Guest access."""
    if settings.AUTH_MODE == "dev":
        if not x_dev_user:
            return None
        role_val = (x_dev_role or "user").strip().lower()
        role = "admin" if role_val == "admin" else "user"
        name = (x_dev_name or x_dev_user).strip()
        return UserContext(id=x_dev_user.strip(), name=name, role=role)

    if settings.AUTH_MODE == "jwt":
        if not authorization:
            return None
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization header must use Bearer token.",
            )
        return _decode_jwt_token(token.strip(), settings)

    if settings.AUTH_MODE == "entra":
        if not authorization:
            return None
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization header must use Bearer token.",
            )
        return _decode_entra_token(token.strip(), settings)

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"Unsupported AUTH_MODE: {settings.AUTH_MODE}",
    )


async def require_user(
    user: Optional[UserContext] = Depends(get_optional_user),
) -> UserContext:
    """Require an authenticated User or Admin (reject Guests with 401)."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


async def require_admin(
    user: UserContext = Depends(require_user),
) -> UserContext:
    """Require an authenticated Admin user (reject others with 403)."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required.",
        )
    return user
