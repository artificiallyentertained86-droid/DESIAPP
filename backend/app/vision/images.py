"""Check, straighten, shrink and strip meal photos before storing or sending them (D4.6)."""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import AppError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000
LONG_SIDE = 1024
JPEG_QUALITY = 80


def prepare_image(data: bytes) -> bytes:
    """Return a JPEG of at most 1024 px on the long side, with no metadata (no GPS location)."""
    if not data:
        raise AppError("invalid_image", "The photo is empty.", 422)
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            width, height = probe.size
        if fmt not in ALLOWED_FORMATS:
            raise AppError("invalid_image", "Send a JPEG, PNG or WebP photo.", 422)
        if width * height > MAX_PIXELS:
            raise AppError("invalid_image", "The photo is too large.", 422)
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)  # turn upright before metadata is dropped
            img = img.convert("RGB")
            img.thumbnail((LONG_SIDE, LONG_SIDE), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            # A fresh JPEG written without exif=... carries no EXIF, GPS or other metadata.
            img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=False)
            return out.getvalue()
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise AppError("invalid_image", "This file could not be read as a photo.", 422) from exc
