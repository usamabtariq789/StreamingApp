from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import Settings, get_settings
from app.main import create_app
from app.services.cache import TTLCache, get_feed_cache
from app.services.db import LocalJsonRepository, get_db_repository
from app.services.storage import LocalStorageService, get_storage_service


@pytest.fixture()
def client(tmp_path: Path):
    """Return a TestClient wired to isolated temporary JSON DB and blob storage."""
    test_settings = Settings(
        APP_REVISION="test-rev",
        AUTH_MODE="dev",
        DB_MODE="local",
        STORAGE_MODE="local",
        LOCAL_DATA_DIR=str(tmp_path),
        PUBLIC_API_BASE_URL="http://testserver",
        MAX_UPLOAD_MB=50,
    )
    repo = LocalJsonRepository(tmp_path / "db.json")
    storage = LocalStorageService(tmp_path / "blobs", public_api_base_url="http://testserver")
    cache = TTLCache(ttl_seconds=30.0)

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db_repository] = lambda: repo
    app.dependency_overrides[get_storage_service] = lambda: storage
    app.dependency_overrides[get_feed_cache] = lambda: cache

    with TestClient(app) as test_client:
        yield test_client


USER_A = {"X-Dev-User": "user-a", "X-Dev-Name": "Alice", "X-Dev-Role": "user"}
USER_B = {"X-Dev-User": "user-b", "X-Dev-Name": "Bob", "X-Dev-Role": "user"}
ADMIN = {"X-Dev-User": "admin-1", "X-Dev-Name": "Moderator", "X-Dev-Role": "admin"}


def _upload_sample_video(client: TestClient, headers: dict, title: str = "My Clip") -> str:
    init_res = client.post(
        "/api/videos/init",
        headers=headers,
        json={
            "title": title,
            "caption": "Testing ClipStream upload",
            "tags": ["azure", "demo"],
            "filename": "clip.mp4",
            "content_type": "video/mp4",
            "file_size_bytes": 1024,
        },
    )
    assert init_res.status_code == 201, init_res.text
    data = init_res.json()
    blob_name = data["blob_name"]

    put_res = client.put(
        f"/api/local-upload/{blob_name}",
        content=b"fake-mp4-video-bytes",
        headers={"Content-Type": "video/mp4", "x-ms-blob-type": "BlockBlob"},
    )
    assert put_res.status_code == 201, put_res.text

    comp_res = client.post(f"/api/videos/{data['video_id']}/complete", headers=headers)
    assert comp_res.status_code == 200, comp_res.text
    assert comp_res.json()["status"] == "published"
    return data["video_id"]


def test_health_check(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert res.headers.get("X-App-Revision") == "test-rev"


def test_guest_permissions(client: TestClient):
    assert client.get("/api/videos").status_code == 200

    init_res = client.post(
        "/api/videos/init",
        json={
            "title": "Blocked",
            "caption": "",
            "tags": [],
            "filename": "a.mp4",
            "content_type": "video/mp4",
            "file_size_bytes": 512,
        },
    )
    assert init_res.status_code == 401
    assert client.post("/api/videos/nonexistent/like").status_code == 401
    assert client.post("/api/videos/nonexistent/comments", json={"text": "hi"}).status_code == 401


def test_upload_flow_and_feed_search(client: TestClient):
    video_id = _upload_sample_video(client, USER_A, title="Sunset Skate")

    feed_res = client.get("/api/videos")
    assert feed_res.status_code == 200
    items = feed_res.json()
    assert len(items) == 1
    assert items[0]["id"] == video_id
    assert items[0]["video_url"].endswith(f"/local-media/{video_id}.mp4")

    search_match = client.get("/api/videos?q=skate").json()
    assert len(search_match) == 1

    search_miss = client.get("/api/videos?q=cooking").json()
    assert len(search_miss) == 0


def test_rejects_oversized_upload(client: TestClient):
    too_big = 51 * 1024 * 1024
    res = client.post(
        "/api/videos/init",
        headers=USER_A,
        json={
            "title": "Too Big",
            "caption": "",
            "tags": [],
            "filename": "huge.mp4",
            "content_type": "video/mp4",
            "file_size_bytes": too_big,
        },
    )
    assert res.status_code == 422


def test_likes_comments_and_rbac_delete(client: TestClient):
    video_id = _upload_sample_video(client, USER_A, title="RBAC Demo")

    # User B likes and unlikes
    like_on = client.post(f"/api/videos/{video_id}/like", headers=USER_B)
    assert like_on.status_code == 200
    assert like_on.json()["likes_count"] == 1
    assert like_on.json()["liked_by_me"] is True

    like_off = client.post(f"/api/videos/{video_id}/like", headers=USER_B)
    assert like_off.status_code == 200
    assert like_off.json()["likes_count"] == 0
    assert like_off.json()["liked_by_me"] is False

    # User A posts a comment
    comment_res = client.post(
        f"/api/videos/{video_id}/comments",
        headers=USER_A,
        json={"text": "First comment!"},
    )
    assert comment_res.status_code == 201
    comment_id = comment_res.json()["id"]

    # User B cannot delete User A's comment or video
    assert client.delete(f"/api/videos/{video_id}/comments/{comment_id}", headers=USER_B).status_code == 403
    assert client.delete(f"/api/videos/{video_id}", headers=USER_B).status_code == 403

    # Admin can delete User A's comment and video
    del_comment = client.delete(f"/api/videos/{video_id}/comments/{comment_id}", headers=ADMIN)
    assert del_comment.status_code == 200

    del_video = client.delete(f"/api/videos/{video_id}", headers=ADMIN)
    assert del_video.status_code == 200
    assert client.get("/api/videos").json() == []


def test_admin_manage_endpoints(client: TestClient):
    vid_a = _upload_sample_video(client, USER_A, title="Alice Video")
    _upload_sample_video(client, USER_B, title="Bob Video")

    # Guest blocked
    assert client.get("/api/videos?all_videos=true").status_code == 401
    assert client.get("/api/videos/admin/users").status_code == 401

    # Regular user blocked
    assert client.get("/api/videos?all_videos=true", headers=USER_A).status_code == 403
    assert client.get("/api/videos/admin/users", headers=USER_A).status_code == 403

    # Admin sees all creators and counts
    users_res = client.get("/api/videos/admin/users", headers=ADMIN)
    assert users_res.status_code == 200
    users = users_res.json()
    assert len(users) == 2
    assert {u["id"]: u["videos_count"] for u in users} == {"user-a": 1, "user-b": 1}

    # Admin can filter all_videos by creator_id
    filtered_res = client.get("/api/videos?all_videos=true&creator_id=user-a", headers=ADMIN)
    assert filtered_res.status_code == 200
    filtered = filtered_res.json()
    assert len(filtered) == 1
    assert filtered[0]["id"] == vid_a


def test_jwt_register_login_and_admin_rbac(tmp_path: Path):
    jwt_settings = Settings(
        APP_REVISION="jwt-test",
        AUTH_MODE="jwt",
        DB_MODE="local",
        STORAGE_MODE="local",
        LOCAL_DATA_DIR=str(tmp_path),
        PUBLIC_API_BASE_URL="http://testserver",
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-bytes-long",
        ADMIN_EMAILS="admin@example.com",
    )
    repo = LocalJsonRepository(tmp_path / "db.json")
    storage = LocalStorageService(tmp_path / "blobs", public_api_base_url="http://testserver")

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: jwt_settings
    app.dependency_overrides[get_db_repository] = lambda: repo
    app.dependency_overrides[get_storage_service] = lambda: storage

    with TestClient(app) as jwt_client:
        jwt_cache = TTLCache(ttl_seconds=30.0)
        app.dependency_overrides[get_feed_cache] = lambda: jwt_cache
        # Register regular user
        reg_user = jwt_client.post(
            "/api/auth/register",
            json={"name": "Normal User", "email": "user@example.com", "password": "secret123"},
        )
        assert reg_user.status_code == 201, reg_user.text
        user_data = reg_user.json()
        assert user_data["user"]["role"] == "user"
        user_headers = {"Authorization": f"Bearer {user_data['access_token']}"}

        # Duplicate email rejected
        dup = jwt_client.post(
            "/api/auth/register",
            json={"name": "Dup", "email": "user@example.com", "password": "secret123"},
        )
        assert dup.status_code == 409

        # Wrong password rejected
        bad_login = jwt_client.post(
            "/api/auth/login",
            json={"email": "user@example.com", "password": "wrongpassword"},
        )
        assert bad_login.status_code == 401

        # Valid login + /api/auth/me
        good_login = jwt_client.post(
            "/api/auth/login",
            json={"email": "user@example.com", "password": "secret123"},
        )
        assert good_login.status_code == 200
        me_res = jwt_client.get("/api/auth/me", headers=user_headers)
        assert me_res.status_code == 200
        assert me_res.json()["email"] == "user@example.com"

        # Regular user blocked from admin endpoint
        assert jwt_client.get("/api/videos/admin/users", headers=user_headers).status_code == 403

        # Register admin user (matching ADMIN_EMAILS)
        reg_admin = jwt_client.post(
            "/api/auth/register",
            json={"name": "Admin User", "email": "admin@example.com", "password": "admin123"},
        )
        assert reg_admin.status_code == 201
        admin_data = reg_admin.json()
        assert admin_data["user"]["role"] == "admin"
        admin_headers = {"Authorization": f"Bearer {admin_data['access_token']}"}
        assert jwt_client.get("/api/videos/admin/users", headers=admin_headers).status_code == 200


def test_feed_cache_hit_miss_and_invalidation(client: TestClient):
    video_id = _upload_sample_video(client, USER_A, title="Cached Clip")

    first = client.get("/api/videos")
    assert first.status_code == 200
    assert first.headers.get("X-Cache") == "MISS"
    assert first.headers.get("X-Process-Time-Ms") is not None

    second = client.get("/api/videos")
    assert second.status_code == 200
    assert second.headers.get("X-Cache") == "HIT"

    # Liking invalidates the feed cache
    assert client.post(f"/api/videos/{video_id}/like", headers=USER_B).status_code == 200

    third = client.get("/api/videos")
    assert third.status_code == 200
    assert third.headers.get("X-Cache") == "MISS"
