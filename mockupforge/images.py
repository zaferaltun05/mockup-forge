"""Decoding of untrusted images: format allow-list and a size check before any pixel is unpacked."""
from __future__ import annotations

import io
import warnings

import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 80_000_000
MAX_EDGE = 4096  # Larger pictures are reduced; no export is wider than this


def open_image(data: bytes) -> Image.Image:
    """Return the image upright, as RGBA or RGB, at most MAX_EDGE pixels long. Raises ValueError."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP"))
        if img.width * img.height > MAX_PIXELS:
            raise ValueError("too_many_pixels")
        img.load()
        img = ImageOps.exif_transpose(img)
    except Image.DecompressionBombError as exc:
        raise ValueError("too_many_pixels") from exc
    except ValueError as exc:
        if str(exc) == "too_many_pixels":
            raise
        raise ValueError("bad_image") from exc
    except (OSError, SyntaxError, EOFError) as exc:
        raise ValueError("bad_image") from exc
    if img.mode.startswith("I"):  # 16-bit gray: Pillow would clip instead of scaling
        img = Image.fromarray((np.asarray(img).astype(np.uint32) >> 8).clip(0, 255).astype(np.uint8))
    has_alpha = "A" in img.getbands() or "transparency" in img.info
    img = img.convert("RGBA" if has_alpha else "RGB")
    img.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
    return img
