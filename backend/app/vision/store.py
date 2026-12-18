"""Where meal photos are kept: encrypted, on local disk or in a private S3 bucket (D7.4, D7.5)."""

import base64
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings, get_settings

LOCAL_PREFIX = "local://"
S3_PREFIX = "s3://"
MAGIC = b"DPE1"  # marks an encrypted photo; files saved before M7 have none


class ImageStore(Protocol):
    def save(self, key: str, data: bytes) -> str: ...
    def load(self, url: str) -> bytes: ...
    def delete(self, url: str) -> None: ...


class LocalImageStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _path(self, key_or_url: str) -> Path:
        key = key_or_url.removeprefix(LOCAL_PREFIX)
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("image key escapes the image folder")
        return path

    def save(self, key: str, data: bytes) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return LOCAL_PREFIX + key

    def load(self, url: str) -> bytes:
        return self._path(url).read_bytes()

    def delete(self, url: str) -> None:
        self._path(url).unlink(missing_ok=True)


class S3ImageStore:
    """A private bucket on any S3-compatible service. Objects are never public."""

    def __init__(self, client: Any, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    @staticmethod
    def _key(url: str) -> str:
        key = url.removeprefix(S3_PREFIX).split("/", 1)[-1] if url.startswith(S3_PREFIX) else url
        if ".." in key.split("/") or key.startswith("/"):
            raise ValueError("bad image key")
        return key

    def save(self, key: str, data: bytes) -> str:
        key = self._key(key)
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType="application/octet-stream",
            ServerSideEncryption="AES256",  # the provider's encryption too, where offered
        )
        return f"{S3_PREFIX}{self.bucket}/{key}"

    def load(self, url: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=self._key(url))["Body"].read()

    def delete(self, url: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._key(url))


class EncryptedImageStore:
    """AES-256-GCM around any store: what lies on disk or in the bucket is unreadable without
    IMAGE_ENCRYPTION_KEY. The image key is bound in, so files cannot be swapped between scans."""

    def __init__(self, inner: ImageStore, key: bytes) -> None:
        self.inner = inner
        self.aead = AESGCM(key)

    def save(self, key: str, data: bytes) -> str:
        nonce = os.urandom(12)
        sealed = MAGIC + nonce + self.aead.encrypt(nonce, data, key.encode())
        return self.inner.save(key, sealed)

    def load(self, url: str) -> bytes:
        blob = self.inner.load(url)
        if not blob.startswith(MAGIC):
            return blob  # saved before M7, unencrypted
        key = url.removeprefix(LOCAL_PREFIX)
        if url.startswith(S3_PREFIX):
            key = S3ImageStore._key(url)
        nonce, sealed = blob[4:16], blob[16:]
        return self.aead.decrypt(nonce, sealed, key.encode())

    def delete(self, url: str) -> None:
        self.inner.delete(url)


def _s3_client(settings: Settings) -> Any:
    import boto3  # only needed when IMAGE_STORE=s3

    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url or None,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region,
    )


@lru_cache
def _store(image_store: str, image_dir: str, key: str) -> ImageStore:
    settings = get_settings()
    inner: ImageStore = (
        S3ImageStore(_s3_client(settings), settings.s3_bucket)
        if image_store == "s3"
        else LocalImageStore(Path(image_dir))
    )
    return EncryptedImageStore(inner, base64.b64decode(key))


def get_image_store() -> ImageStore:
    s = get_settings()
    return _store(s.image_store, str(s.image_dir), s.image_encryption_key)
