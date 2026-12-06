from pathlib import Path
import time
from typing import Dict

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse

from app.config import Settings, get_settings
from app.routers.auth import router as auth_router
from app.routers.videos import router as videos_router
from app.services.storage import LocalStorageService, StorageService, get_storage_service


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(title="ClipStream API", version="0.1.0")

    app.add_middleware(GZipMiddleware, minimum_size=500)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Dev-User",
            "X-Dev-Name",
            "X-Dev-Role",
            "x-ms-blob-type",
        ],
        expose_headers=["X-App-Revision", "X-Cache", "X-Process-Time-Ms"],
    )

    @app.middleware("http")
    async def add_revision_and_timing_headers(request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        settings_provider = request.app.dependency_overrides.get(get_settings, get_settings)
        response.headers["X-App-Revision"] = settings_provider().APP_REVISION
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        return response

    @app.get("/health")
    async def health(cfg: Settings = Depends(get_settings)) -> Dict[str, str]:
        return {
            "status": "ok",
            "revision": cfg.APP_REVISION,
            "auth_mode": cfg.AUTH_MODE,
            "db_mode": cfg.DB_MODE,
            "storage_mode": cfg.STORAGE_MODE,
        }

    app.include_router(auth_router)
    app.include_router(videos_router)

    @app.put("/api/local-upload/{blob_name}", status_code=status.HTTP_201_CREATED)
    async def local_upload(
        blob_name: str,
        request: Request,
        cfg: Settings = Depends(get_settings),
        storage: StorageService = Depends(get_storage_service),
    ) -> Dict[str, str]:
        if cfg.STORAGE_MODE != "local" or not isinstance(storage, LocalStorageService):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Local upload endpoint is only enabled in STORAGE_MODE=local.",
            )
        safe_name = Path(blob_name).name
        if safe_name != blob_name or not safe_name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid blob name.")

        body = await request.body()
        if not body:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty upload body.")
        if len(body) > cfg.max_upload_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {cfg.MAX_UPLOAD_MB} MB.",
            )

        target = storage.blobs_dir / safe_name
        target.write_bytes(body)
        return {"status": "uploaded", "blob_name": safe_name}

    @app.get("/local-media/{blob_name}")
    async def local_media(
        blob_name: str,
        cfg: Settings = Depends(get_settings),
        storage: StorageService = Depends(get_storage_service),
    ) -> FileResponse:
        if cfg.STORAGE_MODE != "local" or not isinstance(storage, LocalStorageService):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Local media endpoint is only enabled in STORAGE_MODE=local.",
            )
        safe_name = Path(blob_name).name
        if safe_name != blob_name or not safe_name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid blob name.")

        target = storage.blobs_dir / safe_name
        if not target.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media not found.")
        return FileResponse(path=target, media_type="video/mp4")

    return app


app = create_app()
