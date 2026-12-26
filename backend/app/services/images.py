"""Server-side image validation, metadata stripping, and blurred preview generation."""

from dataclasses import dataclass
from io import BytesIO

from fastapi import HTTPException, status
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_PHOTOS_PER_ITEM = 3
MAX_ORIGINAL_DIMENSION = 1280
# Guard against decompression bombs (25 megapixels max)
Image.MAX_IMAGE_PIXELS = 25_000_000
ALLOWED_IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}


@dataclass(frozen=True)
class SanitizedImage:
    """Validated image bytes with EXIF stripped plus a blurred preview copy."""

    original_bytes: bytes
    original_mime: str
    extension: str
    preview_bytes: bytes
    preview_mime: str = "image/jpeg"


def validate_and_sanitize_image(raw_bytes: bytes, declared_mime: str | None = None) -> SanitizedImage:
    """Validate image size & format, strip EXIF/GPS metadata, and create a blurred preview."""
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded image file is empty.",
        )

    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Each image must be 5 MB or smaller.",
        )

    if declared_mime and declared_mime.lower() not in {"image/jpeg", "image/jpg", "image/png", "image/webp"}:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only JPEG, PNG, and WebP images are supported.",
        )

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.load()
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="Unsupported image format. Please upload JPEG, PNG, or WebP.",
                )

            mime_type, ext = ALLOWED_IMAGE_FORMATS[fmt]

            # Apply orientation before stripping EXIF so photos stay upright
            oriented = ImageOps.exif_transpose(img)
            oriented.thumbnail((MAX_ORIGINAL_DIMENSION, MAX_ORIGINAL_DIMENSION))
            if oriented.mode not in ("RGB", "RGBA"):
                oriented = oriented.convert("RGB")
            elif oriented.mode == "RGBA" and fmt == "JPEG":
                oriented = oriented.convert("RGB")

            # Re-encode clean original without EXIF/GPS metadata
            clean_buf = BytesIO()
            save_kwargs: dict[str, object] = {}
            if fmt == "JPEG":
                save_kwargs = {"quality": 88, "optimize": True}
            elif fmt == "WEBP":
                save_kwargs = {"quality": 86}
            oriented.save(clean_buf, format=fmt, **save_kwargs)
            clean_bytes = clean_buf.getvalue()

            # Build blurred privacy preview (max 640px, Gaussian blur)
            preview_img = oriented.convert("RGB")
            preview_img.thumbnail((640, 640))
            preview_img = preview_img.filter(ImageFilter.GaussianBlur(radius=18))
            preview_buf = BytesIO()
            preview_img.save(preview_buf, format="JPEG", quality=75, optimize=True)

            return SanitizedImage(
                original_bytes=clean_bytes,
                original_mime=mime_type,
                extension=ext,
                preview_bytes=preview_buf.getvalue(),
            )
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded file is not a valid image.",
        ) from exc
