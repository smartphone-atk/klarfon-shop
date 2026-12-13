import io
import zipfile

import pytest
from PIL import Image

from audit.models import AuditLog
from catalog import image_import
from catalog.image_import import import_images
from catalog.models import PartImage
from tests.conftest import make_part


def photo(width=1200, height=1200, fmt="JPEG"):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 30)).save(buf, format=fmt)
    return buf.getvalue()


def zipped(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    buf.seek(0)
    buf.name = "bilder.zip"
    return buf


@pytest.fixture
def parts(merchants, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    display = make_part("ip13-display", 9900, merchants[0])
    display.title_de = "Display passend für iPhone 13"
    display.save()
    numbered = make_part("ip13-display-2", 5900, merchants[0])
    return display, numbered


@pytest.mark.django_db
def test_check_lists_each_photo_and_saves_nothing(parts):
    result = import_images(
        zipped({"ip13-display.jpg": photo(), "ip13-display-3.jpg": photo()}), commit=False
    )
    assert result.errors == []
    assert [(i.slug, i.position, i.replaces) for i in result.items] == [
        ("ip13-display", 1, False),
        ("ip13-display", 3, False),
    ]
    assert not PartImage.objects.exists()


@pytest.mark.django_db
def test_import_adds_photos_with_alt_text_and_copies(parts, admin_user):
    display, _ = parts
    files = {"fotos/ip13-display.jpg": photo(), "fotos/ip13-display-4.png": photo(fmt="PNG")}
    result = import_images(zipped(files), commit=True, actor=admin_user)
    assert result.errors == []
    images = list(display.images.all())
    assert [(i.position, i.alt_de) for i in images] == [
        (1, "Display passend für iPhone 13"),
        (4, "Display passend für iPhone 13 – Bild 4"),
    ]
    assert all(len(i.variants) == 2 for i in images)  # WebP copies (ADR 0015)
    assert AuditLog.objects.filter(action="partimage.import", actor=admin_user).count() == 2


@pytest.mark.django_db
def test_a_photo_replaces_the_one_at_its_position_only(parts):
    display, _ = parts
    import_images(zipped({"ip13-display.jpg": photo(), "ip13-display-3.jpg": photo()}), commit=True)
    third = display.images.get(position=3).pk
    result = import_images(zipped({"ip13-display.jpg": photo(900, 900)}), commit=True)
    assert [i.replaces for i in result.items] == [True]
    assert display.images.count() == 2
    assert display.images.get(position=1).width == 900
    assert display.images.get(position=3).pk == third


@pytest.mark.django_db
def test_a_slug_ending_in_a_number_is_matched_whole_first(parts):
    _, numbered = parts
    result = import_images(zipped({"ip13-display-2.jpg": photo()}), commit=False)
    assert [(i.slug, i.position) for i in result.items] == [("ip13-display-2", 1)]


@pytest.mark.django_db
def test_problems_are_listed_per_file_and_nothing_is_saved(parts):
    files = {
        "ip13-display.jpg": photo(),
        "gibt-es-nicht.jpg": photo(),
        "ip13-display-5.jpg": photo(300, 300),
        "ip13-display-6.gif": photo(fmt="GIF"),
        "ip13-display-7.jpg": b"kein bild",
        "andere/ip13-display.png": photo(fmt="PNG"),
    }
    result = import_images(zipped(files), commit=True)
    assert {e.name for e in result.errors} == {
        "gibt-es-nicht.jpg",
        "ip13-display-5.jpg",
        "ip13-display-6.gif",
        "ip13-display-7.jpg",
        "andere/ip13-display.png",
    }
    assert not PartImage.objects.exists()


@pytest.mark.django_db
def test_mac_folders_hidden_files_and_folders_are_skipped(parts):
    files = {"__MACOSX/._ip13-display.jpg": b"x", ".DS_Store": b"x", "ip13-display.jpg": photo()}
    result = import_images(zipped(files), commit=False)
    assert result.errors == []
    assert [i.name for i in result.items] == ["ip13-display.jpg"]


@pytest.mark.django_db
def test_not_a_zip_file_is_reported(parts):
    result = import_images(io.BytesIO(b"no zip"), commit=True)
    assert [e.message for e in result.errors] == ["Keine gültige ZIP-Datei."]


@pytest.mark.django_db
def test_size_limits_protect_the_server(parts, monkeypatch):
    monkeypatch.setattr(image_import, "MAX_FILES", 1)
    result = import_images(
        zipped({"ip13-display.jpg": photo(), "ip13-display-2.jpg": photo()}), commit=False
    )
    assert "Höchstens 1 Bilder" in result.errors[0].message
    monkeypatch.setattr(image_import, "MAX_FILES", 10)
    monkeypatch.setattr(image_import, "MAX_FILE_BYTES", 100)
    result = import_images(zipped({"ip13-display.jpg": photo()}), commit=False)
    assert result.errors[0].name == "ip13-display.jpg"
    assert "zu groß" in result.errors[0].message


IMPORT_URL = "/admin/catalog/partimage/import/"


@pytest.mark.django_db
def test_admin_check_and_import(admin_client, parts):
    res = admin_client.post(
        IMPORT_URL, {"file": zipped({"ip13-display.jpg": photo()}), "action": "check"}
    )
    assert res.status_code == 200
    assert "ip13-display" in res.content.decode()
    assert not PartImage.objects.exists()
    res = admin_client.post(
        IMPORT_URL, {"file": zipped({"ip13-display.jpg": photo()}), "action": "import"}
    )
    assert res.status_code == 302
    assert PartImage.objects.count() == 1


@pytest.mark.django_db
def test_image_import_needs_the_admin(client, parts):
    assert client.get(IMPORT_URL).status_code == 302
    client.post(IMPORT_URL, {"file": zipped({"ip13-display.jpg": photo()}), "action": "import"})
    assert not PartImage.objects.exists()


@pytest.mark.django_db
def test_command_checks_by_default(parts, tmp_path):
    from django.core.management import call_command

    path = tmp_path / "bilder.zip"
    path.write_bytes(zipped({"ip13-display.jpg": photo()}).getvalue())
    out = io.StringIO()
    call_command("import_images", str(path), stdout=out)
    assert "1 Bild" in out.getvalue()
    assert not PartImage.objects.exists()
    call_command("import_images", str(path), "--commit", stdout=out)
    assert PartImage.objects.count() == 1


@pytest.mark.django_db
def test_replaced_photos_leave_no_files_behind(parts, django_capture_on_commit_callbacks):
    from django.core.files.storage import storages

    display, _ = parts
    import_images(zipped({"ip13-display.jpg": photo()}), commit=True)
    old = display.images.get()
    old_names = [old.image.name, *(v["name"] for v in old.variants)]
    with django_capture_on_commit_callbacks(execute=True):
        import_images(zipped({"ip13-display.jpg": photo(900, 900)}), commit=True)
    storage = storages["public"]
    assert not any(storage.exists(name) for name in old_names)
    assert storage.exists(display.images.get().image.name)


@pytest.mark.django_db
def test_admin_takes_at_most_the_admin_limit(admin_client, parts, monkeypatch):
    monkeypatch.setattr(image_import, "ADMIN_MAX_FILES", 1)
    files = {"ip13-display.jpg": photo(), "ip13-display-3.jpg": photo()}
    res = admin_client.post(IMPORT_URL, {"file": zipped(files), "action": "import"})
    assert "Höchstens 1 Bilder" in res.content.decode()
    assert not PartImage.objects.exists()
