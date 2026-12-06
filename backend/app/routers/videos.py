from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.auth import get_optional_user, require_admin, require_user
from app.config import Settings, get_settings
from app.models import (
    CommentCreate,
    CommentOut,
    LikeResponse,
    UserContext,
    VideoDetailOut,
    VideoInitRequest,
    VideoInitResponse,
    VideoOut,
)
from app.services.cache import TTLCache, get_feed_cache
from app.services.db import VideoRepository, get_db_repository
from app.services.storage import StorageService, get_storage_service


router = APIRouter(prefix="/api/videos", tags=["videos"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_video_out(
    doc: Dict[str, Any],
    current_user: Optional[UserContext],
    storage: StorageService,
) -> VideoOut:
    liked_by = doc.get("liked_by", [])
    liked_by_me = bool(current_user and current_user.id in liked_by)
    video_url = None
    thumbnail_url = None
    if doc.get("status") == "published":
        video_url = storage.get_read_url(
            blob_name=doc["blob_name"],
            processed_blob_name=doc.get("processed_blob_name"),
        )
        thumbnail_url = storage.get_thumbnail_url(doc.get("thumbnail_blob_name"))
    return VideoOut(
        id=doc["id"],
        title=doc["title"],
        caption=doc.get("caption", ""),
        tags=doc.get("tags", []),
        creator_id=doc["creator_id"],
        creator_name=doc["creator_name"],
        status=doc["status"],
        video_url=video_url,
        thumbnail_url=thumbnail_url,
        likes_count=len(liked_by),
        liked_by_me=liked_by_me,
        comments_count=int(doc.get("comments_count", 0)),
        created_at=doc["created_at"],
    )


@router.get("", response_model=List[VideoOut])
async def list_videos(
    response: Response,
    q: Optional[str] = Query(default=None, max_length=100),
    mine: bool = Query(default=False),
    all_videos: bool = Query(default=False),
    creator_id: Optional[str] = Query(default=None, max_length=120),
    current_user: Optional[UserContext] = Depends(get_optional_user),
    db: VideoRepository = Depends(get_db_repository),
    storage: StorageService = Depends(get_storage_service),
    cache: TTLCache = Depends(get_feed_cache),
) -> List[VideoOut]:
    """List published videos for Guests/Users (with Cache-Aside TTL cache), own videos, or all videos for Admin."""
    if all_videos:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        if current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin privileges required.",
            )
        docs = db.list_videos(q=q, creator_id=creator_id or None, status_filter=None)
    elif mine:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to view your videos.",
            )
        docs = db.list_videos(q=q, creator_id=current_user.id, status_filter=None)
    else:
        cache_key = f"feed:{(q or '').strip().lower()}"
        cached_docs = cache.get(cache_key)
        if cached_docs is not None:
            response.headers["X-Cache"] = "HIT"
            docs = cached_docs
        else:
            docs = db.list_videos(q=q, creator_id=None, status_filter="published")
            cache.set(cache_key, docs)
            response.headers["X-Cache"] = "MISS"
    return [_to_video_out(doc, current_user, storage) for doc in docs]


@router.get("/admin/users")
async def list_creators_for_admin(
    _admin: UserContext = Depends(require_admin),
    db: VideoRepository = Depends(get_db_repository),
) -> List[Dict[str, Any]]:
    """Return distinct creators and their video counts for Admin management."""
    docs = db.list_videos(status_filter=None)
    creators: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        cid = doc["creator_id"]
        if cid not in creators:
            creators[cid] = {
                "id": cid,
                "name": doc.get("creator_name", cid),
                "videos_count": 0,
            }
        creators[cid]["videos_count"] += 1
    return sorted(creators.values(), key=lambda item: item["name"].lower())


@router.get("/{video_id}", response_model=VideoDetailOut)
async def get_video(
    video_id: str,
    current_user: Optional[UserContext] = Depends(get_optional_user),
    db: VideoRepository = Depends(get_db_repository),
    storage: StorageService = Depends(get_storage_service),
) -> VideoDetailOut:
    """Return a video's details and comments."""
    doc = db.get_video(video_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    base = _to_video_out(doc, current_user, storage)
    comments = [CommentOut(**c) for c in db.list_comments(video_id)]
    return VideoDetailOut(**base.model_dump(), comments=comments)


@router.post("/init", response_model=VideoInitResponse, status_code=status.HTTP_201_CREATED)
async def init_video_upload(
    payload: VideoInitRequest,
    user: UserContext = Depends(require_user),
    db: VideoRepository = Depends(get_db_repository),
    storage: StorageService = Depends(get_storage_service),
    settings: Settings = Depends(get_settings),
) -> VideoInitResponse:
    """Create video metadata and issue a short-lived SAS upload URL (Valet Key pattern)."""
    video_id = uuid.uuid4().hex
    blob_name = f"{video_id}.mp4"
    doc = {
        "id": video_id,
        "title": payload.title.strip(),
        "caption": payload.caption.strip(),
        "tags": payload.tags,
        "creator_id": user.id,
        "creator_name": user.name,
        "blob_name": blob_name,
        "processed_blob_name": None,
        "thumbnail_blob_name": None,
        "content_type": payload.content_type,
        "file_size_bytes": payload.file_size_bytes,
        "status": "uploading",
        "liked_by": [],
        "comments_count": 0,
        "created_at": _now_iso(),
    }
    db.create_video(doc)
    upload_url = storage.create_upload_url(
        blob_name=blob_name,
        content_type=payload.content_type,
        expires_minutes=settings.SAS_EXPIRY_MINUTES,
    )
    return VideoInitResponse(
        video_id=video_id,
        upload_url=upload_url,
        blob_name=blob_name,
        expires_in_minutes=settings.SAS_EXPIRY_MINUTES,
    )


@router.post("/{video_id}/complete", response_model=VideoOut)
async def complete_video_upload(
    video_id: str,
    user: UserContext = Depends(require_user),
    db: VideoRepository = Depends(get_db_repository),
    storage: StorageService = Depends(get_storage_service),
    settings: Settings = Depends(get_settings),
    cache: TTLCache = Depends(get_feed_cache),
) -> VideoOut:
    """Mark upload complete after verifying the blob exists in storage."""
    doc = db.get_video(video_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    if doc["creator_id"] != user.id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    if not storage.blob_exists(doc["blob_name"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Video file was not found in storage. Upload the file before completing.",
        )

    if settings.ENABLE_ASYNC_WORKER:
        updated = db.update_video(video_id, {"status": "processing"})
        storage.enqueue_processing_job(
            {"video_id": video_id, "blob_name": doc["blob_name"]}
        )
    else:
        updated = db.update_video(video_id, {"status": "published"})

    cache.clear()
    return _to_video_out(updated or doc, user, storage)


@router.post("/{video_id}/like", response_model=LikeResponse)
async def toggle_like(
    video_id: str,
    user: UserContext = Depends(require_user),
    db: VideoRepository = Depends(get_db_repository),
    cache: TTLCache = Depends(get_feed_cache),
) -> LikeResponse:
    """Toggle like for the authenticated user on a video."""
    updated = db.toggle_like(video_id, user.id)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    cache.clear()
    liked_by = updated.get("liked_by", [])
    return LikeResponse(
        video_id=video_id,
        likes_count=len(liked_by),
        liked_by_me=user.id in liked_by,
    )


@router.post("/{video_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
async def add_comment(
    video_id: str,
    payload: CommentCreate,
    user: UserContext = Depends(require_user),
    db: VideoRepository = Depends(get_db_repository),
    cache: TTLCache = Depends(get_feed_cache),
) -> CommentOut:
    """Post a new comment on a video."""
    if not db.get_video(video_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    comment_doc = {
        "id": uuid.uuid4().hex,
        "video_id": video_id,
        "author_id": user.id,
        "author_name": user.name,
        "text": payload.text,
        "created_at": _now_iso(),
    }
    created = db.add_comment(comment_doc)
    cache.clear()
    return CommentOut(**created)


@router.delete("/{video_id}/comments/{comment_id}", status_code=status.HTTP_200_OK)
async def delete_comment(
    video_id: str,
    comment_id: str,
    user: UserContext = Depends(require_user),
    db: VideoRepository = Depends(get_db_repository),
    cache: TTLCache = Depends(get_feed_cache),
) -> Dict[str, str]:
    """Delete a comment (allowed for comment author or Admin)."""
    comment = db.get_comment(video_id, comment_id)
    if not comment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found.")
    if comment["author_id"] != user.id and user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the comment author or an Admin can delete this comment.",
        )
    db.delete_comment(video_id, comment_id)
    cache.clear()
    return {"status": "deleted", "comment_id": comment_id}


@router.delete("/{video_id}", status_code=status.HTTP_200_OK)
async def delete_video(
    video_id: str,
    user: UserContext = Depends(require_user),
    db: VideoRepository = Depends(get_db_repository),
    storage: StorageService = Depends(get_storage_service),
    cache: TTLCache = Depends(get_feed_cache),
) -> Dict[str, str]:
    """Delete a video and its blobs (allowed for video creator or Admin)."""
    doc = db.get_video(video_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    if doc["creator_id"] != user.id and user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the creator or an Admin can delete this video.",
        )
    storage.delete_blob(
        doc["blob_name"],
        doc.get("processed_blob_name"),
        doc.get("thumbnail_blob_name"),
    )
    db.delete_video(video_id)
    cache.clear()
    return {"status": "deleted", "video_id": video_id}
