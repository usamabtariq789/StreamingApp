from functools import lru_cache
from typing import Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from jwt import PyJWKClient

from app.config import Settings, get_settings
from app.models import UserContext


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
            audience=settings.AZURE_ENTRA_CLIENT_ID,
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
