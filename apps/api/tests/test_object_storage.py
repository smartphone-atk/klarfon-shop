import boto3
import pytest
from moto import mock_aws

from catalog.models import PartImage
from tests.conftest import make_part
from tests.test_images_and_gtin import png

BUCKET = "klarfon-files-test"


def s3_storages():
    options = {
        "bucket_name": BUCKET,
        "region_name": "eu-central-1",
        "access_key": "test-access",
        "secret_key": "test-secret",
    }
    return {
        "default": {"BACKEND": "config.storage.PrivateS3Storage", "OPTIONS": options},
        "public": {"BACKEND": "config.storage.PublicS3Storage", "OPTIONS": options},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture
def bucket(settings):
    with mock_aws():
        s3 = boto3.client("s3", region_name="eu-central-1")
        s3.create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"}
        )
        settings.STORAGES = s3_storages()
        yield s3


def keys(s3):
    return sorted(o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", []))


@pytest.mark.django_db
def test_images_go_to_the_public_prefix_and_keep_api_urls(client, merchants, settings, bucket):
    settings.PUBLIC_API_URL = "https://api.klarfon.example"
    part = make_part("s3-bild", 1000, merchants[0])
    img = PartImage.objects.create(part=part, image=png(600, 600), alt_de="x")
    copy = img.variants[0]["name"]
    assert keys(bucket) == sorted([f"public/{img.image.name}", f"public/{copy}"])
    assert img.image.url == f"https://api.klarfon.example/media/{img.image.name}"
    webp = client.get(f"/media/{copy}")
    assert webp.status_code == 200 and webp["Content-Type"] == "image/webp"
    res = client.get(f"/media/{img.image.name}")
    assert res.status_code == 200
    assert res["Content-Type"] == "image/png"
    assert b"".join(res.streaming_content).startswith(b"\x89PNG")


@pytest.mark.django_db
def test_media_view_never_serves_private_files_from_the_bucket(client, bucket):
    bucket.put_object(Bucket=BUCKET, Key="invoices/2026/RE-1.pdf", Body=b"%PDF secret")
    bucket.put_object(Bucket=BUCKET, Key="public/parts/notes.txt", Body=b"text")
    for path in [
        "invoices/2026/RE-1.pdf",
        "../invoices/2026/RE-1.pdf",
        "parts/../../invoices/2026/RE-1.pdf",
        "parts/notes.txt",  # not an image
        "parts/missing.png",
    ]:
        assert client.get(f"/media/{path}").status_code == 404, path


@pytest.mark.django_db
def test_private_files_have_no_public_url(bucket):
    from django.core.files.storage import storages

    storage = storages["default"]
    name = storage.save("invoices/2026/RE-2.pdf", __import__("io").BytesIO(b"%PDF x"))
    assert keys(bucket) == [name]
    assert storage.open(name).read() == b"%PDF x"
    with pytest.raises(NotImplementedError):
        storage.url(name)
