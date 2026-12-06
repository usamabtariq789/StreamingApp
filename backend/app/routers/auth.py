from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import create_access_token, hash_password, require_user, verify_password
from app.config import Settings, get_settings
from app.models import AuthResponse, LoginRequest, RegisterRequest, UserContext
from app.services.db import VideoRepository, get_db_repository


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    db: VideoRepository = Depends(get_db_repository),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Register a new user account and return an OAuth2 Bearer JWT."""
    existing = db.get_user_by_email(payload.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    role = "admin" if payload.email in settings.admin_email_set else "user"
    user_id = uuid.uuid4().hex
    user_doc = {
        "id": user_id,
        "name": payload.name,
        "email": payload.email,
        "password_hash": hash_password(payload.password),
        "role": role,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.create_user(user_doc)

    user_ctx = UserContext(id=user_id, name=payload.name, email=payload.email, role=role)
    token = create_access_token(user_ctx, settings)
    return AuthResponse(access_token=token, user=user_ctx)


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    db: VideoRepository = Depends(get_db_repository),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate with email and password and issue an OAuth2 Bearer JWT."""
    user_doc = db.get_user_by_email(payload.email)
    if not user_doc or not verify_password(payload.password, user_doc.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    role = "admin" if (
        user_doc.get("role") == "admin" or payload.email in settings.admin_email_set
    ) else "user"
    user_ctx = UserContext(
        id=user_doc["id"],
        name=user_doc["name"],
        email=user_doc.get("email"),
        role=role,
    )
    token = create_access_token(user_ctx, settings)
    return AuthResponse(access_token=token, user=user_ctx)


@router.get("/me", response_model=UserContext)
async def me(user: UserContext = Depends(require_user)) -> UserContext:
    """Return the currently authenticated user's profile and role."""
    return user
