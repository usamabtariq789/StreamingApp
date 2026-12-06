from pathlib import Path
import subprocess
import sys

WORKER_ROOT = Path(__file__).resolve().parent.parent
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from worker import build_thumbnail_cmd, build_transcode_cmd, process_job


class _FakeDownloader:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def readall(self) -> bytes:
        return self._data


class _FakeBlobClient:
    def __init__(self, store: dict, container: str, blob: str) -> None:
        self._store = store
        self._key = (container, blob)

    def download_blob(self) -> _FakeDownloader:
        return _FakeDownloader(self._store[self._key]["data"])

    def upload_blob(self, fh, overwrite: bool = True, content_settings=None) -> None:
        self._store[self._key] = {
            "data": fh.read(),
            "content_type": getattr(content_settings, "content_type", None),
        }


class _FakeBlobService:
    def __init__(self, initial_blobs: dict) -> None:
        self.blobs = dict(initial_blobs)

    def get_blob_client(self, container: str, blob: str) -> _FakeBlobClient:
        return _FakeBlobClient(self.blobs, container, blob)


class _FakeCosmosVideos:
    def __init__(self, docs: dict) -> None:
        self.docs = dict(docs)

    def read_item(self, item: str, partition_key: str) -> dict:
        return dict(self.docs[item])

    def replace_item(self, item: str, body: dict) -> dict:
        self.docs[item] = dict(body)
        return dict(body)


def test_ffmpeg_commands():
    t_cmd = build_transcode_cmd(Path("in.mp4"), Path("out.mp4"))
    assert t_cmd[0] == "ffmpeg"
    assert "+faststart" in t_cmd
    assert "libx264" in t_cmd

    th_cmd = build_thumbnail_cmd(Path("out.mp4"), Path("thumb.jpg"), timestamp="00:00:01")
    assert th_cmd[0] == "ffmpeg"
    assert "-vframes" in th_cmd
    assert "00:00:01" in th_cmd


def test_process_job_transcodes_uploads_and_publishes():
    blob_service = _FakeBlobService(
        {("raw-videos", "vid123.mp4"): {"data": b"raw-video-bytes", "content_type": "video/mp4"}}
    )
    videos_container = _FakeCosmosVideos(
        {
            "vid123": {
                "id": "vid123",
                "blob_name": "vid123.mp4",
                "status": "processing",
                "processed_blob_name": None,
                "thumbnail_blob_name": None,
            }
        }
    )

    def fake_runner(cmd, capture_output=True, text=True):
        out_path = Path(cmd[-1])
        if out_path.suffix == ".mp4":
            out_path.write_bytes(b"optimized-mp4-bytes")
        elif out_path.suffix == ".jpg":
            out_path.write_bytes(b"jpeg-thumb-bytes")
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="", stderr="")

    updated = process_job(
        job={"video_id": "vid123", "blob_name": "vid123.mp4"},
        blob_service=blob_service,
        videos_container=videos_container,
        runner=fake_runner,
    )

    assert updated["status"] == "published"
    assert updated["processed_blob_name"] == "vid123_processed.mp4"
    assert updated["thumbnail_blob_name"] == "vid123_thumb.jpg"

    assert blob_service.blobs[("processed-videos", "vid123_processed.mp4")]["data"] == b"optimized-mp4-bytes"
    assert blob_service.blobs[("processed-videos", "vid123_processed.mp4")]["content_type"] == "video/mp4"
    assert blob_service.blobs[("processed-videos", "vid123_thumb.jpg")]["data"] == b"jpeg-thumb-bytes"
    assert blob_service.blobs[("processed-videos", "vid123_thumb.jpg")]["content_type"] == "image/jpeg"
