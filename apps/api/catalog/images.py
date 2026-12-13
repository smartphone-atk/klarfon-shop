"""Smaller WebP copies of product photos for srcset (ADR 0015).

The original stays untouched (Merchant Center gets it). Copies are upright (EXIF
orientation applied), carry no metadata and are never larger than the original.
"""

import io
import os

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

VARIANT_WIDTHS = (400, 800)
WEBP_QUALITY = 80
ORIGINAL_QUALITY = 92  # re-saved originals: no visible loss

# Formats kept as they are; anything else is stored as PNG.
KEEP_FORMATS = {"JPEG": "jpg", "MPO": "jpg", "PNG": "png", "WEBP": "webp"}


def clean_original(data, name):
    """Upright copy of an uploaded photo without metadata (EXIF incl. GPS, camera,
    text chunks). Returns (bytes, name); the colour profile is kept."""
    source = Image.open(io.BytesIO(data))
    fmt = source.format
    icc = source.info.get("icc_profile")
    source = ImageOps.exif_transpose(source)
    target = "JPEG" if fmt == "MPO" else (fmt if fmt in KEEP_FORMATS else "PNG")
    if target == "JPEG" and source.mode not in ("RGB", "L"):
        source = source.convert("RGB")
    options = {"icc_profile": icc} if icc else {}
    if target in ("JPEG", "WEBP"):
        options["quality"] = ORIGINAL_QUALITY
    if target == "PNG":
        options["optimize"] = True
    buf = io.BytesIO()
    source.save(buf, format=target, **options)  # no exif/pnginfo passed: dropped
    stem = os.path.splitext(name)[0]
    return buf.getvalue(), f"{stem}.{KEEP_FORMATS.get(target, 'png')}"


def build_variants(storage, name):
    """Create the copies of the stored image `name`; returns [{name, width, height}]."""
    with storage.open(name, "rb") as fh:
        source = Image.open(io.BytesIO(fh.read()))
        source.load()
    source = ImageOps.exif_transpose(source)
    if source.mode not in ("RGB", "RGBA"):
        has_alpha = source.mode in ("LA", "PA") or "transparency" in source.info
        source = source.convert("RGBA" if has_alpha else "RGB")
    stem = os.path.splitext(name)[0]
    variants = []
    for width in VARIANT_WIDTHS:
        if width >= source.width:
            continue
        height = round(source.height * width / source.width)
        copy = source.resize((width, height), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        copy.save(buf, format="WEBP", quality=WEBP_QUALITY, method=6)  # no exif passed
        saved = storage.save(f"{stem}-{width}w.webp", ContentFile(buf.getvalue()))
        variants.append({"name": saved, "width": width, "height": height})
    return variants


def delete_variants(storage, variants):
    for v in variants:
        storage.delete(v["name"])
