import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional

from azure.cosmos import CosmosClient
from azure.storage.blob import BlobServiceClient, ContentSettings
from azure.storage.queue import QueueClient
from dotenv import load_dotenv


load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("clipstream-worker")


def build_transcode_cmd(input_path: Path, output_path: Path) -> List[str]:
    """Build FFmpeg command to transcode video to web-optimized H.264 MP4."""
    return [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "28",
        "-movflags",
        "+faststart",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        str(output_path),
    ]


def build_thumbnail_cmd(
    input_path: Path,
    thumb_path: Path,
    timestamp: str = "00:00:01",
) -> List[str]:
    """Build FFmpeg command to extract a single JPEG thumbnail frame."""
    return [
        "ffmpeg",
        "-y",
        "-ss",
        timestamp,
        "-i",
        str(input_path),
        "-vframes",
        "1",
        "-q:v",
        "2",
        str(thumb_path),
    ]


def process_job(
    job: Dict[str, Any],
    blob_service: BlobServiceClient,
    videos_container: Any,
    raw_container: str = "raw-videos",
    processed_container: str = "processed-videos",
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> Dict[str, Any]:
    """Download raw video, transcode + extract thumbnail via FFmpeg, upload, and publish."""
    video_id = job["video_id"]
    blob_name = job["blob_name"]
    processed_blob_name = f"{video_id}_processed.mp4"
    thumbnail_blob_name: Optional[str] = f"{video_id}_thumb.jpg"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        raw_path = tmp / blob_name
        processed_path = tmp / processed_blob_name
        thumb_path = tmp / thumbnail_blob_name

        # 1. Download raw video from raw-videos
        raw_blob = blob_service.get_blob_client(container=raw_container, blob=blob_name)
        raw_bytes = raw_blob.download_blob().readall()
        raw_path.write_bytes(raw_bytes)
        logger.info("Downloaded %s (%d bytes)", blob_name, len(raw_bytes))

        # 2. Transcode to web-optimized MP4 (fallback to raw file on FFmpeg failure)
        transcode_res = runner(
            build_transcode_cmd(raw_path, processed_path),
            capture_output=True,
            text=True,
        )
        if transcode_res.returncode != 0 or not processed_path.is_file():
            logger.warning(
                "FFmpeg transcode failed for %s (rc=%s); falling back to raw video.",
                video_id,
                transcode_res.returncode,
            )
            upload_video_path = raw_path
        else:
            upload_video_path = processed_path

        # 3. Extract thumbnail (retry at 00:00:00 for clips shorter than 1s)
        thumb_res = runner(
            build_thumbnail_cmd(upload_video_path, thumb_path, timestamp="00:00:01"),
            capture_output=True,
            text=True,
        )
        if thumb_res.returncode != 0 or not thumb_path.is_file():
            thumb_res = runner(
                build_thumbnail_cmd(upload_video_path, thumb_path, timestamp="00:00:00"),
                capture_output=True,
                text=True,
            )
        if thumb_res.returncode != 0 or not thumb_path.is_file():
            logger.warning("Thumbnail extraction failed for %s; continuing without poster.", video_id)
            thumbnail_blob_name = None

        # 4. Upload processed MP4 and optional thumbnail to processed-videos
        proc_blob = blob_service.get_blob_client(
            container=processed_container,
            blob=processed_blob_name,
        )
        with upload_video_path.open("rb") as fh:
            proc_blob.upload_blob(
                fh,
                overwrite=True,
                content_settings=ContentSettings(content_type="video/mp4"),
            )

        if thumbnail_blob_name:
            thumb_blob = blob_service.get_blob_client(
                container=processed_container,
                blob=thumbnail_blob_name,
            )
            with thumb_path.open("rb") as fh:
                thumb_blob.upload_blob(
                    fh,
                    overwrite=True,
                    content_settings=ContentSettings(content_type="image/jpeg"),
                )

    # 5. Update Cosmos DB record to published
    doc = videos_container.read_item(item=video_id, partition_key=video_id)
    doc["status"] = "published"
    doc["processed_blob_name"] = processed_blob_name
    doc["thumbnail_blob_name"] = thumbnail_blob_name
    updated = videos_container.replace_item(item=video_id, body=doc)
    logger.info("Published video %s (thumb=%s)", video_id, thumbnail_blob_name)
    return updated


def run_worker_loop() -> None:
    """Poll Azure Storage Queue and process FFmpeg jobs continuously."""
    storage_conn = os.environ["AZURE_STORAGE_CONNECTION_STRING"]
    cosmos_endpoint = os.environ["AZURE_COSMOS_ENDPOINT"]
    cosmos_key = os.environ["AZURE_COSMOS_KEY"]
    cosmos_db_name = os.getenv("AZURE_COSMOS_DATABASE", "clipstream")
    raw_container = os.getenv("AZURE_BLOB_RAW_CONTAINER", "raw-videos")
    processed_container = os.getenv("AZURE_BLOB_PROCESSED_CONTAINER", "processed-videos")
    queue_name = os.getenv("AZURE_QUEUE_NAME", "video-jobs")
    poll_seconds = float(os.getenv("WORKER_POLL_SECONDS", "5"))

    blob_service = BlobServiceClient.from_connection_string(storage_conn)
    queue_client = QueueClient.from_connection_string(storage_conn, queue_name=queue_name)
    try:
        queue_client.create_queue()
    except Exception:
        pass

    cosmos_client = CosmosClient(cosmos_endpoint, credential=cosmos_key)
    db = cosmos_client.get_database_client(cosmos_db_name)
    videos_container = db.get_container_client("videos")

    logger.info("Worker listening on queue '%s'...", queue_name)
    while True:
        messages = queue_client.receive_messages(messages_per_page=1, visibility_timeout=300)
        processed_any = False
        for msg in messages:
            processed_any = True
            try:
                job = json.loads(msg.content)
                process_job(
                    job=job,
                    blob_service=blob_service,
                    videos_container=videos_container,
                    raw_container=raw_container,
                    processed_container=processed_container,
                )
                queue_client.delete_message(msg)
            except Exception:
                logger.exception("Failed processing queue message id=%s", msg.id)
        if not processed_any:
            time.sleep(poll_seconds)


if __name__ == "__main__":
    run_worker_loop()
