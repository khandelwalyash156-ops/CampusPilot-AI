"""Storage abstraction supporting local filesystem and S3-compatible object storage (e.g. Cloudflare R2)."""

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from backend.database import BASE_DIR


class StorageBackend:
    def save_bytes(self, key: str, data: bytes) -> str:
        raise NotImplementedError

    def read_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    @contextmanager
    def open_local_path(self, key: str) -> Iterator[Path]:
        raise NotImplementedError


class LocalStorageBackend(StorageBackend):
    def __init__(self, root_dir: Path = BASE_DIR):
        self.root_dir = Path(root_dir)

    def _resolve(self, key: str) -> Path:
        key_path = Path(key)
        resolved = (key_path if key_path.is_absolute() else (self.root_dir / key_path)).resolve()
        root_resolved = self.root_dir.resolve()
        if resolved != root_resolved and root_resolved not in resolved.parents:
            raise ValueError("Invalid storage key outside root directory")
        return resolved

    def save_bytes(self, key: str, data: bytes) -> str:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(target.suffix + ".tmp")
        tmp_path.write_bytes(data)
        os.replace(tmp_path, target)
        return Path(key).as_posix()

    def read_bytes(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve(key)
        if target.exists() and target.is_file():
            target.unlink()

    def exists(self, key: str) -> bool:
        return self._resolve(key).exists()

    @contextmanager
    def open_local_path(self, key: str) -> Iterator[Path]:
        yield self._resolve(key)


class S3StorageBackend(StorageBackend):
    def __init__(
        self,
        bucket: str,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        region_name: str = "auto",
        client=None,
    ):
        if not bucket:
            raise ValueError("CAMPUSPILOT_S3_BUCKET is required for S3 storage")
        self.bucket = bucket
        if client is not None:
            self.client = client
        else:
            import boto3

            self.client = boto3.client(
                "s3",
                endpoint_url=endpoint_url or None,
                aws_access_key_id=access_key_id or None,
                aws_secret_access_key=secret_access_key or None,
                region_name=region_name,
            )

    def save_bytes(self, key: str, data: bytes) -> str:
        clean_key = key.lstrip("/")
        self.client.put_object(
            Bucket=self.bucket,
            Key=clean_key,
            Body=data,
            ContentType="application/pdf",
        )
        return clean_key

    def read_bytes(self, key: str) -> bytes:
        clean_key = key.lstrip("/")
        response = self.client.get_object(Bucket=self.bucket, Key=clean_key)
        return response["Body"].read()

    def delete(self, key: str) -> None:
        clean_key = key.lstrip("/")
        self.client.delete_object(Bucket=self.bucket, Key=clean_key)

    def exists(self, key: str) -> bool:
        clean_key = key.lstrip("/")
        try:
            self.client.head_object(Bucket=self.bucket, Key=clean_key)
            return True
        except Exception:
            return False

    @contextmanager
    def open_local_path(self, key: str) -> Iterator[Path]:
        data = self.read_bytes(key)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(data)
            tmp_path = Path(tmp.name)
        try:
            yield tmp_path
        finally:
            if tmp_path.exists():
                tmp_path.unlink()


def get_storage_backend(root_dir: Path | None = None) -> StorageBackend:
    backend_type = os.getenv("CAMPUSPILOT_STORAGE_BACKEND", "local").strip().lower()
    if backend_type == "s3":
        return S3StorageBackend(
            bucket=os.getenv("CAMPUSPILOT_S3_BUCKET", "").strip(),
            endpoint_url=os.getenv("CAMPUSPILOT_S3_ENDPOINT_URL", "").strip() or None,
            access_key_id=os.getenv("CAMPUSPILOT_S3_ACCESS_KEY_ID", "").strip() or None,
            secret_access_key=os.getenv("CAMPUSPILOT_S3_SECRET_ACCESS_KEY", "").strip() or None,
            region_name=os.getenv("CAMPUSPILOT_S3_REGION", "auto").strip() or "auto",
        )
    if backend_type == "local":
        return LocalStorageBackend(root_dir=root_dir or BASE_DIR)
    raise ValueError(f"Unsupported storage backend: {backend_type}")
