"""Product photos in bulk from a ZIP file (ADR 0021).

File names say where a photo goes: `<slug>.jpg` is the part's first photo,
`<slug>-3.jpg` its third. Every file is checked first; the photos are saved only
when no file has a problem. Saving goes through PartImage as in the admin, so
originals lose their metadata and get their WebP copies.
"""

import io
import os
import re
import zipfile
from dataclasses import dataclass, field

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image

from audit.services import record

from .models import MIN_IMAGE_EDGE, Part, PartImage

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_FILES = 300
# The admin saves within one web request (gunicorn: 30 s); about 0.7 s per photo
# measured locally, slower on a small instance. Larger sets: the command.
ADMIN_MAX_FILES = 15
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_TOTAL_BYTES = 500 * 1024 * 1024
MAX_POSITION = 20
_NUMBERED = re.compile(r"(?P<slug>.+)-(?P<position>\d{1,2})")


@dataclass
class FileError:
    name: str
    message: str


@dataclass
class ImageItem:
    name: str
    slug: str
    position: int
    replaces: bool
    part: Part = field(repr=False)
    data: bytes = field(repr=False)


@dataclass
class ImageImportResult:
    errors: list = field(default_factory=list)
    items: list = field(default_factory=list)


def _skipped(name):
    parts = name.split("/")
    return name.endswith("/") or "__MACOSX" in parts or any(p.startswith(".") for p in parts)


def _target(stem):
    """(part, position) for a file name without extension, or None."""
    part = Part.objects.filter(slug=stem).first()
    if part:
        return part, 1
    match = _NUMBERED.fullmatch(stem)
    if match:
        part = Part.objects.filter(slug=match["slug"]).first()
        if part:
            return part, int(match["position"])
    return None


def _check_photo(data):
    """An error message, or None for a usable photo."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt, (width, height) = img.format, img.size
    except Exception:  # Pillow raises many kinds for broken or hostile files
        return "Kein lesbares Bild."
    if fmt not in FORMATS:
        return f"Format {fmt} wird nicht angenommen (JPEG, PNG oder WebP)."
    if width < MIN_IMAGE_EDGE or height < MIN_IMAGE_EDGE:
        return f"Bild ist {width}×{height} px. Mindestens {MIN_IMAGE_EDGE}×{MIN_IMAGE_EDGE} px."
    return None


def _alt_text(part, position):
    text = part.title_de if position == 1 else f"{part.title_de} – Bild {position}"
    return text[:200]


def import_images(fileobj, *, commit, actor=None, max_files=None):
    """Check every photo in the ZIP; with commit=True and no problems, save them all."""
    max_files = MAX_FILES if max_files is None else max_files
    result = ImageImportResult()
    try:
        archive = zipfile.ZipFile(fileobj)
    except zipfile.BadZipFile:
        result.errors.append(FileError("", "Keine gültige ZIP-Datei."))
        return result
    with archive:
        entries = [i for i in archive.infolist() if not _skipped(i.filename)]
        if len(entries) > max_files:
            result.errors.append(FileError("", f"Höchstens {max_files} Bilder pro Datei."))
            return result
        if sum(i.file_size for i in entries) > MAX_TOTAL_BYTES:
            limit = MAX_TOTAL_BYTES // 1024 // 1024
            result.errors.append(FileError("", f"Entpackt höchstens {limit} MB."))
            return result
        seen = set()
        for info in entries:
            name = info.filename
            stem, ext = os.path.splitext(os.path.basename(name))
            if ext.lower() not in EXTENSIONS:
                result.errors.append(FileError(name, "Nur .jpg, .jpeg, .png oder .webp."))
                continue
            target = _target(stem)
            if target is None:
                result.errors.append(FileError(name, f"Kein Teil mit dem Slug {stem!r}."))
                continue
            part, position = target
            if not 1 <= position <= MAX_POSITION:
                result.errors.append(FileError(name, f"Bildnummer 1 bis {MAX_POSITION}."))
                continue
            if (part.pk, position) in seen:
                result.errors.append(FileError(name, f"Bild {position} von {part.slug} doppelt."))
                continue
            seen.add((part.pk, position))
            # Read at most one byte past the limit: the size in the ZIP header may lie.
            with archive.open(info) as fh:
                data = fh.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                limit = MAX_FILE_BYTES // 1024 // 1024
                result.errors.append(FileError(name, f"Datei zu groß (höchstens {limit} MB)."))
                continue
            problem = _check_photo(data)
            if problem:
                result.errors.append(FileError(name, problem))
                continue
            replaces = part.images.filter(position=position).exists()
            result.items.append(ImageItem(name, part.slug, position, replaces, part, data))
    if result.errors or not commit:
        return result
    with transaction.atomic():
        for item in result.items:
            old = item.part.images.filter(position=item.position).first()
            before = (
                {"part": item.part.pk, "image": old.image.name, "position": old.position}
                if old
                else None
            )
            if old:
                old.delete()  # its files go once the transaction commits
            image = PartImage.objects.create(
                part=item.part,
                image=ContentFile(item.data, name=os.path.basename(item.name)),
                alt_de=_alt_text(item.part, item.position),
                position=item.position,
            )
            after = {"part": item.part.pk, "image": image.image.name, "position": item.position}
            record("partimage.import", image, before=before, after=after, actor=actor)
    return result
