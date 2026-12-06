from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from azure.storage.blob import BlobSasPermissions, BlobServiceClient, generate_blob_sas
from azure.storage.queue import QueueClient

from app.config import Settings, get_settings


logger = logging.getLogger(__name__)


class StorageService(ABC):
    """Abstract storage interface supporting local disk and Azure Blob SAS."""

    @abstractmethod
    def create_upload_url(self, blob_name: str, content_type: str, expires_minutes: int) -> str:
        """Generate a short-lived direct upload URL (Valet Key pattern)."""

    @abstractmethod
    def get_read_url(self, blob_name: str, processed_blob_name: Optional[str] = None) -> Optional[str]:
        """Generate a playable URL for a published video."""

    @abstractmethod
    def get_thumbnail_url(self, thumbnail_blob_name: Optional[str]) -> Optional[str]:
        """Generate a read URL for a generated thumbnail image."""

    @abstractmethod
    def blob_exists(self, blob_name: str) -> bool:
        """Verify that an uploaded blob exists in raw storage."""

    @abstractmethod
    def delete_blob(
        self,
        blob_name: str,
        processed_blob_name: Optional[str] = None,
        thumbnail_blob_name: Optional[str] = None,
    ) -> None:
        """Delete raw, processed, and thumbnail blobs if present."""

    @abstractmethod
    def enqueue_processing_job(self, payload: Dict[str, Any]) -> None:
        """Enqueue a media processing job for async workers."""


class LocalStorageService(StorageService):
    """Local filesystem storage service simulating SAS direct uploads."""

    def __init__(self, blobs_dir: Path, public_api_base_url: str) -> None:
        self._blobs_dir = blobs_dir
        self._public_api_base_url = public_api_base_url.rstrip("/")
        self._blobs_dir.mkdir(parents=True, exist_ok=True)

    @property
    def blobs_dir(self) -> Path:
        return self._blobs_dir

    def create_upload_url(self, blob_name: str, content_type: str, expires_minutes: int) -> str:
        return f"{self._public_api_base_url}/api/local-upload/{blob_name}"

    def get_read_url(self, blob_name: str, processed_blob_name: Optional[str] = None) -> Optional[str]:
        target = processed_blob_name or blob_name
        if not (self._blobs_dir / Path(target).name).is_file():
            return None
        return f"{self._public_api_base_url}/local-media/{Path(target).name}"

    def get_thumbnail_url(self, thumbnail_blob_name: Optional[str]) -> Optional[str]:
        if not thumbnail_blob_name:
            return None
        safe_name = Path(thumbnail_blob_name).name
        if not (self._blobs_dir / safe_name).is_file():
            return None
        return f"{self._public_api_base_url}/local-media/{safe_name}"

    def blob_exists(self, blob_name: str) -> bool:
        return (self._blobs_dir / Path(blob_name).name).is_file()

    def delete_blob(
        self,
        blob_name: str,
        processed_blob_name: Optional[str] = None,
        thumbnail_blob_name: Optional[str] = None,
    ) -> None:
        for candidate in {blob_name, processed_blob_name, thumbnail_blob_name}:
            if not candidate:
                continue
            target = self._blobs_dir / Path(candidate).name
            if target.is_file():
                target.unlink()

    def enqueue_processing_job(self, payload: Dict[str, Any]) -> None:
        logger.info("Local mode enqueue_processing_job skipped: %s", payload)


class AzureBlobStorageService(StorageService):
    """Azure Blob Storage (SAS Valet Key) and Storage Queue implementation."""

    def __init__(
        self,
        connection_string: str,
        account_name: str,
        account_key: str,
        raw_container: str,
        processed_container: str,
        queue_name: str,
        sas_expiry_minutes: int,
    ) -> None:
        if not connection_string or not account_name or not account_key:
            raise RuntimeError(
                "AZURE_STORAGE_CONNECTION_STRING, AZURE_STORAGE_ACCOUNT_NAME, "
                "and AZURE_STORAGE_ACCOUNT_KEY must be set when STORAGE_MODE=azure."
            )
        self._connection_string = connection_string
        self._account_name = account_name
        self._account_key = account_key
        self._raw_container = raw_container
        self._processed_container = processed_container
        self._queue_name = queue_name
        self._sas_expiry_minutes = sas_expiry_minutes

        self._blob_service = BlobServiceClient.from_connection_string(connection_string)
        self._ensure_containers()

    def _ensure_containers(self) -> None:
        for container_name in (self._raw_container, self._processed_container):
            client = self._blob_service.get_container_client(container_name)
            if not client.exists():
                client.create_container()

    def create_upload_url(self, blob_name: str, content_type: str, expires_minutes: int) -> str:
        expiry = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
        sas_token = generate_blob_sas(
            account_name=self._account_name,
            container_name=self._raw_container,
            blob_name=blob_name,
            account_key=self._account_key,
            permission=BlobSasPermissions(write=True, create=True),
            expiry=expiry,
        )
        return (
            f"https://{self._account_name}.blob.core.windows.net/"
            f"{self._raw_container}/{blob_name}?{sas_token}"
        )

    def get_read_url(self, blob_name: str, processed_blob_name: Optional[str] = None) -> Optional[str]:
        container = self._processed_container if processed_blob_name else self._raw_container
        target_blob = processed_blob_name or blob_name
        expiry = datetime.now(timezone.utc) + timedelta(minutes=max(60, self._sas_expiry_minutes))
        sas_token = generate_blob_sas(
            account_name=self._account_name,
            container_name=container,
            blob_name=target_blob,
            account_key=self._account_key,
            permission=BlobSasPermissions(read=True),
            expiry=expiry,
        )
        return (
            f"https://{self._account_name}.blob.core.windows.net/"
            f"{container}/{target_blob}?{sas_token}"
        )

    def get_thumbnail_url(self, thumbnail_blob_name: Optional[str]) -> Optional[str]:
        if not thumbnail_blob_name:
            return None
        expiry = datetime.now(timezone.utc) + timedelta(minutes=max(60, self._sas_expiry_minutes))
        sas_token = generate_blob_sas(
            account_name=self._account_name,
            container_name=self._processed_container,
            blob_name=thumbnail_blob_name,
            account_key=self._account_key,
            permission=BlobSasPermissions(read=True),
            expiry=expiry,
        )
        return (
            f"https://{self._account_name}.blob.core.windows.net/"
            f"{self._processed_container}/{thumbnail_blob_name}?{sas_token}"
        )

    def blob_exists(self, blob_name: str) -> bool:
        blob_client = self._blob_service.get_blob_client(
            container=self._raw_container, blob=blob_name
        )
        return blob_client.exists()

    def delete_blob(
        self,
        blob_name: str,
        processed_blob_name: Optional[str] = None,
        thumbnail_blob_name: Optional[str] = None,
    ) -> None:
        raw_client = self._blob_service.get_blob_client(
            container=self._raw_container, blob=blob_name
        )
        if raw_client.exists():
            raw_client.delete_blob()
        for target_blob in (processed_blob_name, thumbnail_blob_name):
            if target_blob:
                proc_client = self._blob_service.get_blob_client(
                    container=self._processed_container, blob=target_blob
                )
                if proc_client.exists():
                    proc_client.delete_blob()

    def enqueue_processing_job(self, payload: Dict[str, Any]) -> None:
        queue_client = QueueClient.from_connection_string(
            self._connection_string, queue_name=self._queue_name
        )
        try:
            queue_client.create_queue()
        except Exception:
            pass
        queue_client.send_message(json.dumps(payload))


@lru_cache()
def _build_storage_service(
    storage_mode: str,
    local_data_dir: str,
    public_api_base_url: str,
    connection_string: str,
    account_name: str,
    account_key: str,
    raw_container: str,
    processed_container: str,
    queue_name: str,
    sas_expiry_minutes: int,
) -> StorageService:
    if storage_mode == "local":
        return LocalStorageService(
            blobs_dir=Path(local_data_dir) / "blobs",
            public_api_base_url=public_api_base_url,
        )
    if storage_mode == "azure":
        return AzureBlobStorageService(
            connection_string=connection_string,
            account_name=account_name,
            account_key=account_key,
            raw_container=raw_container,
            processed_container=processed_container,
            queue_name=queue_name,
            sas_expiry_minutes=sas_expiry_minutes,
        )
    raise RuntimeError(f"Unsupported STORAGE_MODE: {storage_mode}")


def get_storage_service() -> StorageService:
    """FastAPI dependency returning the configured StorageService."""
    settings: Settings = get_settings()
    return _build_storage_service(
        storage_mode=settings.STORAGE_MODE,
        local_data_dir=settings.LOCAL_DATA_DIR,
        public_api_base_url=settings.PUBLIC_API_BASE_URL,
        connection_string=settings.AZURE_STORAGE_CONNECTION_STRING,
        account_name=settings.AZURE_STORAGE_ACCOUNT_NAME,
        account_key=settings.AZURE_STORAGE_ACCOUNT_KEY,
        raw_container=settings.AZURE_BLOB_RAW_CONTAINER,
        processed_container=settings.AZURE_BLOB_PROCESSED_CONTAINER,
        queue_name=settings.AZURE_QUEUE_NAME,
        sas_expiry_minutes=settings.SAS_EXPIRY_MINUTES,
    )
