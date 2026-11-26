import os

from django.core.exceptions import ValidationError
from PIL import Image

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 15 * 1024 * 1024
MAX_DIM = 6000


def validate_product_image(f):
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in ALLOWED_EXT:
        raise ValidationError("Only JPG, PNG or WEBP images are allowed.")
    if f.size > MAX_BYTES:
        raise ValidationError("Image is too large (maximum 15 MB).")
    try:
        img = Image.open(f)
        img.verify()
        f.seek(0)
        img = Image.open(f)
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise ValidationError("The file is not a real JPG, PNG or WEBP image.")
        if img.width > MAX_DIM or img.height > MAX_DIM:
            raise ValidationError(f"Image is too big in pixels (max {MAX_DIM}px).")
    except ValidationError:
        raise
    except Exception:
        raise ValidationError("This file is not a valid image.")
    finally:
        f.seek(0)
