
import io
import logging
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

MAX_OPTIMIZED_DIMENSION = 1600
WEBP_QUALITY = 84


def optimize_product_image(instance, original_field="image"):
    """
    Create an optimized WebP copy of a product or gallery image.

    The original uploaded image is never overwritten.
    The optimized copy is stored separately in optimized_image.
    """

    original = getattr(instance, original_field, None)
    optimized = getattr(instance, "optimized_image", None)

    if not original:
        if optimized:
            optimized.delete(save=False)
            instance.optimized_image = None
            instance.save(update_fields=["optimized_image"])
        return False

    try:
        original.open("rb")

        with Image.open(original) as source:
            image = ImageOps.exif_transpose(source)
            image.thumbnail(
                (MAX_OPTIMIZED_DIMENSION, MAX_OPTIMIZED_DIMENSION),
                Image.Resampling.LANCZOS,
            )

            if image.mode in ("RGBA", "LA") or (
                image.mode == "P" and "transparency" in image.info
            ):
                image = image.convert("RGBA")
            else:
                image = image.convert("RGB")

            output = io.BytesIO()

            image.save(
                output,
                format="WEBP",
                quality=WEBP_QUALITY,
                method=6,
            )

        output.seek(0)

        filename = f"{uuid.uuid4().hex}.webp"

        if optimized:
            optimized.delete(save=False)

        instance.optimized_image.save(
            filename,
            ContentFile(output.read()),
            save=False,
        )

        instance.save(update_fields=["optimized_image"])

        return True

    except (UnidentifiedImageError, OSError, ValueError):
        logger.exception(
            "Could not optimize image for %s",
            instance.__class__.__name__,
        )
        return False

    except Exception:
        logger.exception(
            "Unexpected image optimization error for %s",
            instance.__class__.__name__,
        )
        return False

    finally:
        try:
            original.close()
        except Exception:
            pass
