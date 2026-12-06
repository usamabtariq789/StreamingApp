from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings


class UserContext(BaseModel):
    """Authenticated user identity and RBAC role."""

    id: str
    name: str
    email: Optional[str] = None
    role: Literal["user", "admin"] = "user"


class VideoInitRequest(BaseModel):
    """Metadata and file details sent before direct-to-blob upload."""

    title: str = Field(..., min_length=1, max_length=120)
    caption: str = Field(default="", max_length=500)
    tags: List[str] = Field(default_factory=list, max_length=10)
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str = Field(..., min_length=1, max_length=100)
    file_size_bytes: int = Field(..., gt=0)

    @field_validator("content_type")
    @classmethod
    def validate_content_type(cls, value: str) -> str:
        if not value.lower().startswith("video/"):
            raise ValueError("Only video/* content types are allowed.")
        return value.lower()

    @field_validator("file_size_bytes")
    @classmethod
    def validate_file_size(cls, value: int) -> int:
        max_bytes = get_settings().max_upload_bytes
        if value > max_bytes:
            max_mb = get_settings().MAX_UPLOAD_MB
            raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")
        return value

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: List[str]) -> List[str]:
        cleaned: List[str] = []
        for tag in value:
            t = tag.strip().lstrip("#").lower()
            if t and t not in cleaned:
                cleaned.append(t[:30])
        return cleaned


class VideoInitResponse(BaseModel):
    """Response containing short-lived Valet Key upload URL."""

    video_id: str
    upload_url: str
    blob_name: str
    expires_in_minutes: int


class CommentCreate(BaseModel):
    """Payload to post a new comment on a video."""

    text: str = Field(..., min_length=1, max_length=500)

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Comment text cannot be empty.")
        return cleaned


class CommentOut(BaseModel):
    """Public comment representation."""

    id: str
    video_id: str
    author_id: str
    author_name: str
    text: str
    created_at: str


class VideoOut(BaseModel):
    """Public video representation returned by API endpoints."""

    id: str
    title: str
    caption: str
    tags: List[str]
    creator_id: str
    creator_name: str
    status: str
    video_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    likes_count: int
    liked_by_me: bool
    comments_count: int
    created_at: str


class VideoDetailOut(VideoOut):
    """Video representation including its ordered comments."""

    comments: List[CommentOut] = Field(default_factory=list)


class LikeResponse(BaseModel):
    """Result of toggling a like on a video."""

    video_id: str
    likes_count: int
    liked_by_me: bool


class RegisterRequest(BaseModel):
    """User registration payload."""

    name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name cannot be empty.")
        return cleaned


class LoginRequest(BaseModel):
    """User login payload."""

    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class AuthResponse(BaseModel):
    """OAuth2 Bearer token response."""

    access_token: str
    token_type: str = "bearer"
    user: UserContext
