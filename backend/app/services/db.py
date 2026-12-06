from abc import ABC, abstractmethod
from functools import lru_cache
import json
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional

from azure.cosmos import CosmosClient, PartitionKey, exceptions as cosmos_exceptions

from app.config import Settings, get_settings


class VideoRepository(ABC):
    """Abstract repository interface for video metadata and comments."""

    @abstractmethod
    def create_video(self, video_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a new video document."""

    @abstractmethod
    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a single video document by ID."""

    @abstractmethod
    def list_videos(
        self,
        q: Optional[str] = None,
        creator_id: Optional[str] = None,
        status_filter: Optional[str] = "published",
    ) -> List[Dict[str, Any]]:
        """List videos filtered by search query, creator, and status."""

    @abstractmethod
    def update_video(self, video_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update fields on an existing video document."""

    @abstractmethod
    def delete_video(self, video_id: str) -> bool:
        """Delete a video document and its associated comments."""

    @abstractmethod
    def toggle_like(self, video_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        """Toggle a user's like on a video and return the updated document."""

    @abstractmethod
    def list_comments(self, video_id: str) -> List[Dict[str, Any]]:
        """Return all comments for a video ordered chronologically."""

    @abstractmethod
    def add_comment(self, comment_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Add a comment and increment the video's comments_count."""

    @abstractmethod
    def get_comment(self, video_id: str, comment_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a specific comment by ID."""

    @abstractmethod
    def delete_comment(self, video_id: str, comment_id: str) -> bool:
        """Delete a comment and decrement the video's comments_count."""

    @abstractmethod
    def create_user(self, user_doc: Dict[str, Any]) -> Dict[str, Any]:
        """Persist a new user record."""

    @abstractmethod
    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        """Fetch a user by lowercase email."""

    @abstractmethod
    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a user by ID."""


class LocalJsonRepository(VideoRepository):
    """Thread-safe local JSON file store for zero-cost local development and testing."""

    def __init__(self, data_file: Path) -> None:
        self._data_file = data_file
        self._lock = threading.Lock()
        self._data_file.parent.mkdir(parents=True, exist_ok=True)
        if not self._data_file.exists():
            self._write_raw({"videos": {}, "comments": {}, "users": {}})

    def _read_raw(self) -> Dict[str, Any]:
        with self._data_file.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def _write_raw(self, payload: Dict[str, Any]) -> None:
        tmp_path = self._data_file.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
        tmp_path.replace(self._data_file)

    def create_video(self, video_doc: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            data = self._read_raw()
            data["videos"][video_doc["id"]] = video_doc
            self._write_raw(data)
            return dict(video_doc)

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._read_raw()
            doc = data["videos"].get(video_id)
            return dict(doc) if doc else None

    def list_videos(
        self,
        q: Optional[str] = None,
        creator_id: Optional[str] = None,
        status_filter: Optional[str] = "published",
    ) -> List[Dict[str, Any]]:
        with self._lock:
            data = self._read_raw()
            results: List[Dict[str, Any]] = []
            query = q.strip().lower() if q else ""

            for doc in data["videos"].values():
                if status_filter and doc.get("status") != status_filter:
                    continue
                if creator_id and doc.get("creator_id") != creator_id:
                    continue
                if query:
                    haystack = " ".join(
                        [
                            doc.get("title", ""),
                            doc.get("caption", ""),
                            doc.get("creator_name", ""),
                            " ".join(doc.get("tags", [])),
                        ]
                    ).lower()
                    if query not in haystack:
                        continue
                results.append(dict(doc))

            results.sort(key=lambda item: item.get("created_at", ""), reverse=True)
            return results

    def update_video(self, video_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._read_raw()
            doc = data["videos"].get(video_id)
            if not doc:
                return None
            doc.update(updates)
            data["videos"][video_id] = doc
            self._write_raw(data)
            return dict(doc)

    def delete_video(self, video_id: str) -> bool:
        with self._lock:
            data = self._read_raw()
            if video_id not in data["videos"]:
                return False
            del data["videos"][video_id]
            data["comments"].pop(video_id, None)
            self._write_raw(data)
            return True

    def toggle_like(self, video_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._read_raw()
            doc = data["videos"].get(video_id)
            if not doc:
                return None
            liked_by = list(doc.get("liked_by", []))
            if user_id in liked_by:
                liked_by.remove(user_id)
            else:
                liked_by.append(user_id)
            doc["liked_by"] = liked_by
            data["videos"][video_id] = doc
            self._write_raw(data)
            return dict(doc)

    def list_comments(self, video_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            data = self._read_raw()
            comments = list(data["comments"].get(video_id, []))
            comments.sort(key=lambda item: item.get("created_at", ""))
            return comments

    def add_comment(self, comment_doc: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            data = self._read_raw()
            video_id = comment_doc["video_id"]
            video = data["videos"].get(video_id)
            video_comments = list(data["comments"].get(video_id, []))
            video_comments.append(comment_doc)
            data["comments"][video_id] = video_comments
            if video is not None:
                video["comments_count"] = len(video_comments)
                data["videos"][video_id] = video
            self._write_raw(data)
            return dict(comment_doc)

    def get_comment(self, video_id: str, comment_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._read_raw()
            for comment in data["comments"].get(video_id, []):
                if comment.get("id") == comment_id:
                    return dict(comment)
            return None

    def delete_comment(self, video_id: str, comment_id: str) -> bool:
        with self._lock:
            data = self._read_raw()
            video_comments = list(data["comments"].get(video_id, []))
            filtered = [c for c in video_comments if c.get("id") != comment_id]
            if len(filtered) == len(video_comments):
                return False
            data["comments"][video_id] = filtered
            video = data["videos"].get(video_id)
            if video is not None:
                video["comments_count"] = len(filtered)
                data["videos"][video_id] = video
            self._write_raw(data)
            return True

    def create_user(self, user_doc: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            data = self._read_raw()
            users = data.setdefault("users", {})
            users[user_doc["id"]] = user_doc
            self._write_raw(data)
            return dict(user_doc)

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        target = email.strip().lower()
        with self._lock:
            data = self._read_raw()
            for user in data.get("users", {}).values():
                if user.get("email", "").lower() == target:
                    return dict(user)
            return None

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            data = self._read_raw()
            user = data.get("users", {}).get(user_id)
            return dict(user) if user else None


class CosmosRepository(VideoRepository):
    """Azure Cosmos DB for NoSQL repository implementation."""

    def __init__(self, endpoint: str, key: str, database_name: str) -> None:
        if not endpoint or not key:
            raise RuntimeError("AZURE_COSMOS_ENDPOINT and AZURE_COSMOS_KEY must be set.")
        self._client = CosmosClient(endpoint, credential=key)
        self._db = self._client.create_database_if_not_exists(
            id=database_name,
            offer_throughput=400,
        )
        self._videos = self._db.create_container_if_not_exists(
            id="videos",
            partition_key=PartitionKey(path="/id"),
        )
        self._comments = self._db.create_container_if_not_exists(
            id="comments",
            partition_key=PartitionKey(path="/video_id"),
        )
        self._users = self._db.create_container_if_not_exists(
            id="users",
            partition_key=PartitionKey(path="/id"),
        )

    def create_video(self, video_doc: Dict[str, Any]) -> Dict[str, Any]:
        return self._videos.create_item(body=video_doc)

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        try:
            return self._videos.read_item(item=video_id, partition_key=video_id)
        except cosmos_exceptions.CosmosResourceNotFoundError:
            return None

    def list_videos(
        self,
        q: Optional[str] = None,
        creator_id: Optional[str] = None,
        status_filter: Optional[str] = "published",
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Dict[str, Any]] = []

        if status_filter:
            clauses.append("c.status = @status")
            params.append({"name": "@status", "value": status_filter})
        if creator_id:
            clauses.append("c.creator_id = @creator_id")
            params.append({"name": "@creator_id", "value": creator_id})

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query_sql = f"SELECT * FROM c {where_sql} ORDER BY c.created_at DESC"
        items = list(
            self._videos.query_items(
                query=query_sql,
                parameters=params,
                enable_cross_partition_query=True,
            )
        )

        if q and q.strip():
            needle = q.strip().lower()
            items = [
                doc
                for doc in items
                if needle
                in " ".join(
                    [
                        doc.get("title", ""),
                        doc.get("caption", ""),
                        doc.get("creator_name", ""),
                        " ".join(doc.get("tags", [])),
                    ]
                ).lower()
            ]
        return items

    def update_video(self, video_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        doc = self.get_video(video_id)
        if not doc:
            return None
        doc.update(updates)
        return self._videos.replace_item(item=video_id, body=doc)

    def delete_video(self, video_id: str) -> bool:
        try:
            self._videos.delete_item(item=video_id, partition_key=video_id)
        except cosmos_exceptions.CosmosResourceNotFoundError:
            return False

        for comment in self.list_comments(video_id):
            try:
                self._comments.delete_item(item=comment["id"], partition_key=video_id)
            except cosmos_exceptions.CosmosResourceNotFoundError:
                pass
        return True

    def toggle_like(self, video_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        doc = self.get_video(video_id)
        if not doc:
            return None
        liked_by = list(doc.get("liked_by", []))
        if user_id in liked_by:
            liked_by.remove(user_id)
        else:
            liked_by.append(user_id)
        doc["liked_by"] = liked_by
        return self._videos.replace_item(item=video_id, body=doc)

    def list_comments(self, video_id: str) -> List[Dict[str, Any]]:
        return list(
            self._comments.query_items(
                query="SELECT * FROM c WHERE c.video_id = @video_id ORDER BY c.created_at ASC",
                parameters=[{"name": "@video_id", "value": video_id}],
                partition_key=video_id,
            )
        )

    def add_comment(self, comment_doc: Dict[str, Any]) -> Dict[str, Any]:
        created = self._comments.create_item(body=comment_doc)
        video = self.get_video(comment_doc["video_id"])
        if video:
            video["comments_count"] = int(video.get("comments_count", 0)) + 1
            self._videos.replace_item(item=video["id"], body=video)
        return created

    def get_comment(self, video_id: str, comment_id: str) -> Optional[Dict[str, Any]]:
        try:
            return self._comments.read_item(item=comment_id, partition_key=video_id)
        except cosmos_exceptions.CosmosResourceNotFoundError:
            return None

    def delete_comment(self, video_id: str, comment_id: str) -> bool:
        try:
            self._comments.delete_item(item=comment_id, partition_key=video_id)
        except cosmos_exceptions.CosmosResourceNotFoundError:
            return False

        video = self.get_video(video_id)
        if video:
            video["comments_count"] = max(0, int(video.get("comments_count", 0)) - 1)
            self._videos.replace_item(item=video["id"], body=video)
        return True

    def create_user(self, user_doc: Dict[str, Any]) -> Dict[str, Any]:
        return self._users.create_item(body=user_doc)

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        target = email.strip().lower()
        items = list(
            self._users.query_items(
                query="SELECT * FROM c WHERE c.email = @email",
                parameters=[{"name": "@email", "value": target}],
                enable_cross_partition_query=True,
            )
        )
        return items[0] if items else None

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        try:
            return self._users.read_item(item=user_id, partition_key=user_id)
        except cosmos_exceptions.CosmosResourceNotFoundError:
            return None


@lru_cache()
def _build_db_repository(db_mode: str, local_data_dir: str, endpoint: str, key: str, database_name: str) -> VideoRepository:
    if db_mode == "local":
        return LocalJsonRepository(Path(local_data_dir) / "db.json")
    if db_mode == "cosmos":
        return CosmosRepository(endpoint=endpoint, key=key, database_name=database_name)
    raise RuntimeError(f"Unsupported DB_MODE: {db_mode}")


def get_db_repository() -> VideoRepository:
    """FastAPI dependency returning the configured VideoRepository."""
    settings: Settings = get_settings()
    return _build_db_repository(
        db_mode=settings.DB_MODE,
        local_data_dir=settings.LOCAL_DATA_DIR,
        endpoint=settings.AZURE_COSMOS_ENDPOINT,
        key=settings.AZURE_COSMOS_KEY,
        database_name=settings.AZURE_COSMOS_DATABASE,
    )
