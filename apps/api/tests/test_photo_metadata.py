import io
from io import StringIO

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.core.management import call_command
from PIL import Image, PngImagePlugin

from catalog.models import PartImage
from tests.conftest import make_part

GPS_IFD = 0x8825


def phone_jpeg(width=1000, height=600, orientation=6):
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010F] = "Kamera-Hersteller"
    exif.get_ifd(GPS_IFD).update({1: "N", 2: (52.0, 31.0, 12.0)})  # Berlin
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 30)).save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def stored(name):
    with storages["public"].open(name, "rb") as fh:
        img = Image.open(io.BytesIO(fh.read()))
        img.load()
        return img


@pytest.fixture
def part(merchants, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    return make_part("foto-metadaten", 1000, merchants[0])


@pytest.mark.django_db
def test_uploaded_phone_photo_is_stored_upright_without_location_or_camera_data(part):
    img = PartImage.objects.create(
        part=part, image=ContentFile(phone_jpeg(), name="handy.jpg"), alt_de="x"
    )
    original = stored(img.image.name)
    assert original.format == "JPEG"
    assert original.size == (600, 1000)  # turned upright
    assert (img.width, img.height) == (600, 1000)
    exif = original.getexif()
    assert not exif and not exif.get_ifd(GPS_IFD)


@pytest.mark.django_db
def test_png_text_chunks_are_removed(part):
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", "Aufgenommen in der Werkstatt")
    buf = io.BytesIO()
    Image.new("RGB", (800, 800), (0, 90, 0)).save(buf, format="PNG", pnginfo=info)
    img = PartImage.objects.create(
        part=part, image=ContentFile(buf.getvalue(), name="teil.png"), alt_de="x"
    )
    original = stored(img.image.name)
    assert original.format == "PNG"
    assert "Comment" not in original.info


@pytest.mark.django_db
def test_saving_again_does_not_touch_the_stored_original(part):
    img = PartImage.objects.create(
        part=part, image=ContentFile(phone_jpeg(), name="handy.jpg"), alt_de="x"
    )
    name = img.image.name
    img.alt_de = "neu"
    img.save()
    assert img.image.name == name


@pytest.mark.django_db
def test_command_cleans_photos_uploaded_before(part):
    raw = storages["public"].save("parts/alt.jpg", ContentFile(phone_jpeg()))
    (img,) = PartImage.objects.bulk_create(
        [PartImage(part=part, image=raw, alt_de="alt", width=1000, height=600)]
    )
    assert stored(raw).getexif()  # still has metadata, saved before this change
    call_command("build_image_variants", "--clean-originals", stdout=StringIO())
    img.refresh_from_db()
    original = stored(img.image.name)
    assert not original.getexif()
    assert original.size == (600, 1000) and (img.width, img.height) == (600, 1000)
    assert not storages["public"].exists(raw)
    assert [v["width"] for v in img.variants] == [400]
