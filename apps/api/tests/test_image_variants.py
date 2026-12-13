import io
from io import StringIO

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.core.management import call_command
from PIL import Image

from catalog.models import PartImage
from tests.conftest import make_part


def upload(width, height, fmt="PNG", mode="RGB", exif=None, name="foto.png"):
    buf = io.BytesIO()
    img = Image.new(mode, (width, height), (10, 120, 200) if mode == "RGB" else (10, 120, 200, 128))
    if exif is not None:
        img.save(buf, format=fmt, exif=exif)
    else:
        img.save(buf, format=fmt)
    return ContentFile(buf.getvalue(), name=name)


def opened(name):
    with storages["public"].open(name, "rb") as fh:
        img = Image.open(io.BytesIO(fh.read()))
        img.load()
        return img


@pytest.fixture
def part(merchants, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    return make_part("bild-varianten", 1000, merchants[0])


@pytest.mark.django_db
def test_upload_creates_400_and_800_px_webp_copies(part):
    img = PartImage.objects.create(part=part, image=upload(1200, 900), alt_de="x")
    assert [(v["width"], v["height"]) for v in img.variants] == [(400, 300), (800, 600)]
    for v in img.variants:
        assert v["name"].startswith("parts/") and v["name"].endswith(".webp")
        copy = opened(v["name"])
        assert copy.format == "WEBP"
        assert copy.size == (v["width"], v["height"])


@pytest.mark.django_db
def test_small_photos_are_never_enlarged(part):
    img = PartImage.objects.create(part=part, image=upload(600, 600), alt_de="x")
    assert [v["width"] for v in img.variants] == [400]


@pytest.mark.django_db
def test_phone_photos_are_turned_upright_and_lose_their_metadata(part):
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: rotate 90° clockwise to display
    exif[0x010F] = "Kamera-Hersteller"
    photo = upload(1000, 600, fmt="JPEG", exif=exif, name="handy.jpg")
    img = PartImage.objects.create(part=part, image=photo, alt_de="x")
    first = img.variants[0]
    assert (first["width"], first["height"]) == (400, 667)
    assert not opened(first["name"]).getexif()


@pytest.mark.django_db
def test_transparent_images_stay_transparent(part):
    img = PartImage.objects.create(part=part, image=upload(800, 800, mode="RGBA"), alt_de="x")
    assert opened(img.variants[0]["name"]).mode == "RGBA"


@pytest.mark.django_db
def test_saving_again_keeps_the_copies_and_a_new_photo_replaces_them(part):
    img = PartImage.objects.create(part=part, image=upload(1200, 900), alt_de="x")
    before = list(img.variants)
    img.alt_de = "neu"
    img.save()
    assert img.variants == before
    img.image = upload(900, 900, name="anders.png")
    img.save()
    assert img.variants != before
    assert all("anders" in v["name"] for v in img.variants)
    for old in before:
        assert not storages["public"].exists(old["name"])


@pytest.mark.django_db
def test_api_offers_the_copies_for_srcset(client, part, settings):
    settings.PUBLIC_API_URL = "https://api.klarfon.example"
    PartImage.objects.create(part=part, image=upload(1200, 900), alt_de="x")
    detail = client.get(f"/api/v1/parts/{part.slug}/").json()["images"][0]
    assert [v["width"] for v in detail["variants"]] == [400, 800]
    assert detail["variants"][0]["url"].startswith("https://api.klarfon.example/media/parts/")
    listed = client.get("/api/v1/parts/").json()["results"][0]["image"]
    assert [v["width"] for v in listed["variants"]] == [400, 800]


@pytest.mark.django_db
def test_media_view_serves_the_webp_copies(client, part):
    img = PartImage.objects.create(part=part, image=upload(1200, 900), alt_de="x")
    res = client.get(f"/media/{img.variants[0]['name']}")
    assert res.status_code == 200
    assert res["Content-Type"] == "image/webp"


@pytest.mark.django_db
def test_command_builds_missing_copies_for_older_images(part):
    img = PartImage.objects.create(part=part, image=upload(1200, 900), alt_de="x")
    PartImage.objects.filter(pk=img.pk).update(variants=[])
    out = StringIO()
    call_command("build_image_variants", stdout=out)
    img.refresh_from_db()
    assert [v["width"] for v in img.variants] == [400, 800]
    assert "1" in out.getvalue()
