"""Where meal photos are kept. Local disk now; a private S3-compatible store comes in M7 (D4.7)."""

from pathlib import Path
from typing import Protocol

from app.core.config import get_settings

LOCAL_PREFIX = "local://"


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


def get_image_store() -> ImageStore:
    return LocalImageStore(get_settings().image_dir)
