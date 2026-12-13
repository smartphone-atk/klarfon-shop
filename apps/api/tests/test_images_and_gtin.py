import io

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from catalog.gtin import is_valid_gtin
from catalog.models import PartImage
from tests.conftest import make_part


def png(width, height):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (200, 200, 200)).save(buf, format="PNG")
    return SimpleUploadedFile("bild.png", buf.getvalue(), content_type="image/png")


@pytest.mark.parametrize(
    "code,ok",
    [
        ("4006381333931", True),
        ("4006381333932", False),
        ("96385074", True),
        ("036000291452", True),
        ("00012345600012", True),
        ("abc", False),
        ("", False),
        ("123", False),
    ],
)
def test_gtin_checksum(code, ok):
    assert is_valid_gtin(code) is ok


@pytest.mark.django_db
def test_part_rejects_an_invalid_ean(merchants):
    part = make_part("mit-ean", 1000, merchants[0])
    part.ean = "4006381333932"
    with pytest.raises(ValidationError):
        part.full_clean()
    part.ean = "4006381333931"
    part.full_clean()


@pytest.mark.django_db
def test_small_images_are_rejected(merchants, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    part = make_part("bild-teil", 1000, merchants[0])
    img = PartImage(part=part, image=png(400, 600), alt_de="Rückseite")
    with pytest.raises(ValidationError):
        img.full_clean()
    ok = PartImage(part=part, image=png(800, 800), alt_de="Rückseite")
    ok.full_clean()
    ok.save()
    assert (ok.width, ok.height) == (800, 800)


@pytest.mark.django_db
def test_api_lists_images_in_order_with_absolute_urls(client, merchants, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.PUBLIC_API_URL = "https://api.klarfon.example"
    part = make_part("bild-api", 1000, merchants[0])
    PartImage.objects.create(part=part, image=png(600, 600), alt_de="Zweites", position=2)
    PartImage.objects.create(part=part, image=png(700, 500), alt_de="Erstes", position=1)
    body = client.get("/api/v1/parts/bild-api/").json()
    assert [i["alt"] for i in body["images"]] == ["Erstes", "Zweites"]
    first = body["images"][0]
    assert first["url"].startswith("https://api.klarfon.example/media/parts/")
    assert (first["width"], first["height"]) == (700, 500)
    listed = client.get("/api/v1/parts/").json()["results"][0]
    assert listed["image"]["alt"] == "Erstes"


@pytest.mark.django_db
def test_public_media_serves_images_but_never_invoices(client, merchants, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    part = make_part("bild-media", 1000, merchants[0])
    img = PartImage.objects.create(part=part, image=png(600, 600), alt_de="x")
    res = client.get(f"/media/{img.image.name}")
    assert res.status_code == 200
    assert res["Content-Type"] == "image/png"
    (tmp_path / "invoices").mkdir()
    (tmp_path / "invoices" / "RE-1.pdf").write_bytes(b"%PDF secret")
    for path in ["invoices/RE-1.pdf", "parts/../invoices/RE-1.pdf", "../invoices/RE-1.pdf"]:
        assert client.get(f"/media/{path}").status_code == 404


@pytest.mark.django_db
def test_admin_upload_rejects_small_image(client, merchants, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    user = get_user_model().objects.create_superuser("chef", "c@example.com", "x-test-only")
    client.force_login(user)
    part = make_part("admin-bild", 1000, merchants[0])
    res = client.post(
        "/admin/catalog/partimage/add/",
        {"part": part.pk, "image": png(300, 300), "alt_de": "zu klein", "position": 1},
    )
    assert res.status_code == 200 and "500" in res.content.decode()
    assert PartImage.objects.count() == 0
