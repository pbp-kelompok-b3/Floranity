from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from PIL import Image, UnidentifiedImageError

ALLOWED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PHOTO_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PHOTO_SIZE_BYTES = 5 * 1024 * 1024
MAX_PHOTO_PIXELS = 25_000_000


def validate_journal_photo(photo):
    """Ensure uploaded journal photos are valid JPG, JPEG, PNG, or WebP images."""
    if not photo or not isinstance(photo, UploadedFile):
        return photo

    extension = Path(photo.name or "").suffix.lower()
    if extension not in ALLOWED_PHOTO_EXTENSIONS:
        raise ValidationError("Format foto harus JPG, JPEG, PNG, atau WebP.")

    if photo.size > MAX_PHOTO_SIZE_BYTES:
        raise ValidationError("Ukuran foto maksimal 5 MB.")

    try:
        photo.seek(0)
        with Image.open(photo) as image:
            image_format = (image.format or "").upper()
            width, height = image.size
            if image_format not in ALLOWED_PHOTO_FORMATS:
                raise ValidationError("Format foto harus JPG, JPEG, PNG, atau WebP.")
            if width * height > MAX_PHOTO_PIXELS:
                raise ValidationError("Resolusi foto terlalu besar. Maksimal 25 megapiksel.")
            image.verify()
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError("File foto tidak valid. Gunakan gambar JPG, JPEG, PNG, atau WebP.")
    finally:
        try:
            photo.seek(0)
        except Exception:
            pass

    return photo
