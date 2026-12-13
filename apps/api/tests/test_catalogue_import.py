import io

import pytest

from audit.models import AuditLog
from catalog.importer import import_catalogue
from catalog.models import DeviceModel, Offer, Part, PartSpec
from tests.conftest import make_part

HEADER = (
    "slug;titel;teiletyp;marke;geraete;kurzname;preis;mwst;ean;haendler;haendler_artikelnr;"
    "bestand;zustand;bewertung;gewaehrleistung_monate;daten: Panel;daten: Helligkeit"
)


def csv_file(*rows, header=HEADER, bom=False):
    text = "\n".join([header, *rows]) + "\n"
    return io.BytesIO((("﻿" if bom else "") + text).encode("utf-8"))


def row(merchant, **over):
    values = {
        "slug": "ip13-display-oled",
        "titel": "Display (OLED) passend für iPhone 13",
        "teiletyp": "Display",
        "marke": "Apple",
        "geraete": "iPhone 13 | iPhone 13 mini",
        "kurzname": "OLED",
        "preis": "149,90",
        "mwst": "19",
        "ean": "",
        "haendler": merchant.name,
        "haendler_artikelnr": "M-1",
        "bestand": "4",
        "zustand": "Nachbau",
        "bewertung": "4",
        "gewaehrleistung_monate": "",
        "daten: Panel": "Soft-OLED",
        "daten: Helligkeit": "Sehr nah am Original",
    }
    values.update(over)
    return ";".join(values[k.strip()] for k in HEADER.split(";"))


@pytest.mark.django_db
def test_dry_run_checks_everything_and_saves_nothing(merchants):
    result = import_catalogue(csv_file(row(merchants[0])), commit=False)
    assert result.errors == []
    assert (result.created, result.updated) == (1, 0)
    assert not Part.objects.exists()
    assert not DeviceModel.objects.exists()


@pytest.mark.django_db
def test_import_creates_part_devices_offer_and_specs(merchants, admin_user):
    result = import_catalogue(csv_file(row(merchants[0]), bom=True), commit=True, actor=admin_user)
    assert result.errors == []
    part = Part.objects.get(slug="ip13-display-oled")
    assert part.sale_price_gross_cents == 14990
    assert part.vat_rate_bp == 1900
    assert part.part_type == "display"
    assert part.variant_name_de == "OLED"
    assert sorted(d.name for d in part.devices.all()) == ["iPhone 13", "iPhone 13 mini"]
    offer = Offer.objects.get(part=part, merchant=merchants[0])
    assert (offer.condition, offer.quality_grade, offer.stock_qty) == ("aftermarket", 4, 4)
    assert offer.warranty_months == 24  # empty cell: the legal minimum for new goods
    assert [(s.label_de, s.value_de) for s in part.specs.all()] == [
        ("Panel", "Soft-OLED"),
        ("Helligkeit", "Sehr nah am Original"),
    ]
    assert AuditLog.objects.filter(action="part.import", actor=admin_user).count() == 1
    assert AuditLog.objects.filter(action="offer.import").count() == 1


@pytest.mark.django_db
def test_a_second_import_updates_by_slug_and_logs_before_and_after(merchants, admin_user):
    import_catalogue(csv_file(row(merchants[0])), commit=True, actor=admin_user)
    result = import_catalogue(
        csv_file(row(merchants[0], preis="139,90", bestand="0", **{"daten: Panel": ""})),
        commit=True,
        actor=admin_user,
    )
    assert (result.created, result.updated) == (0, 1)
    part = Part.objects.get(slug="ip13-display-oled")
    assert part.sale_price_gross_cents == 13990
    assert Offer.objects.get(part=part).stock_qty == 0
    # An empty spec cell removes that row; other specs stay.
    assert list(part.specs.values_list("label_de", flat=True)) == ["Helligkeit"]
    entry = AuditLog.objects.filter(action="part.import").latest("pk")
    assert entry.before["sale_price_gross_cents"] == 14990
    assert entry.after["sale_price_gross_cents"] == 13990


@pytest.mark.django_db
def test_one_bad_row_stops_the_whole_import_and_names_row_and_column(merchants):
    good = row(merchants[0])
    bad = row(merchants[0], slug="zweites-teil", preis="12,345", bewertung="7")
    result = import_catalogue(csv_file(good, bad), commit=True)
    assert not Part.objects.exists()
    messages = {(e.line, e.column) for e in result.errors}
    assert (3, "preis") in messages
    assert (3, "bewertung") in messages


@pytest.mark.django_db
def test_unknown_merchant_type_and_condition_are_reported(merchants):
    bad = row(merchants[0], haendler="Gibt es nicht", teiletyp="Akku", zustand="neuwertig")
    result = import_catalogue(csv_file(bad), commit=False)
    assert {e.column for e in result.errors} == {"haendler", "teiletyp", "zustand"}


@pytest.mark.django_db
def test_warranty_below_the_legal_minimum_is_refused(merchants):
    result = import_catalogue(
        csv_file(row(merchants[0], gewaehrleistung_monate="12")), commit=False
    )
    assert [e.column for e in result.errors] == ["gewaehrleistung_monate"]
    used = row(merchants[0], zustand="Aufbereitet", gewaehrleistung_monate="12")
    assert import_catalogue(csv_file(used), commit=False).errors == []


@pytest.mark.django_db
def test_missing_required_columns_are_reported_once(merchants):
    result = import_catalogue(csv_file("x,y", header="titel,preis"), commit=False)
    assert len(result.errors) == 1
    assert result.errors[0].line == 1
    assert "teiletyp" in result.errors[0].message


@pytest.mark.django_db
def test_comma_separated_files_and_generated_slugs_work(merchants):
    header = (
        "titel,teiletyp,marke,geraete,preis,haendler,haendler_artikelnr,bestand,zustand,bewertung"
    )
    line = (
        'Rückseite schwarz iPhone 14,back_cover,Apple,iPhone 14,"24,90",'
        f"{merchants[1].name},R-1,3,aftermarket,3"
    )
    result = import_catalogue(csv_file(line, header=header), commit=True)
    assert result.errors == []
    part = Part.objects.get()
    assert part.slug == "ruckseite-schwarz-iphone-14"
    assert part.vat_rate_bp == 1900  # empty or missing VAT column: 19 %


@pytest.mark.django_db
def test_existing_offers_of_other_merchants_are_left_alone(merchants):
    part = make_part("ip13-display-oled", 9900, merchants[1])
    import_catalogue(csv_file(row(merchants[0])), commit=True)
    assert Offer.objects.filter(part=part).count() == 2
    assert (
        Offer.objects.get(part=part, merchant=merchants[1]).merchant_sku == "SKU-ip13-display-oled"
    )
    assert PartSpec.objects.filter(part=part).count() == 2


IMPORT_URL = "/admin/catalog/part/import/"


def upload(client, merchants, action, **over):
    data = csv_file(row(merchants[0], **over))
    data.name = "teile.csv"
    return client.post(IMPORT_URL, {"file": data, "action": action})


@pytest.mark.django_db
def test_admin_check_shows_counts_and_saves_nothing(admin_client, merchants):
    res = upload(admin_client, merchants, "check")
    assert res.status_code == 200
    assert "1 neu" in res.content.decode()
    assert not Part.objects.exists()


@pytest.mark.django_db
def test_admin_import_saves_and_logs_the_user(admin_client, admin_user, merchants):
    res = upload(admin_client, merchants, "import")
    assert res.status_code == 302
    assert Part.objects.filter(slug="ip13-display-oled").exists()
    assert AuditLog.objects.filter(action="part.import", actor=admin_user).exists()


@pytest.mark.django_db
def test_admin_import_with_errors_lists_them_and_saves_nothing(admin_client, merchants):
    res = upload(admin_client, merchants, "import", preis="zwölf")
    body = res.content.decode()
    assert res.status_code == 200
    assert "preis" in body and "Zeile 2" in body
    assert not Part.objects.exists()


@pytest.mark.django_db
def test_admin_template_lists_every_column(admin_client):
    res = admin_client.get(IMPORT_URL + "vorlage.csv")
    assert res.status_code == 200
    header = res.content.decode("utf-8-sig").splitlines()[0].split(";")
    assert {"titel", "preis", "haendler", "bewertung", "daten: Panel"} <= set(header)


@pytest.mark.django_db
def test_import_needs_the_admin(client, merchants):
    assert client.get(IMPORT_URL).status_code == 302
    assert upload(client, merchants, "import").status_code == 302
    assert not Part.objects.exists()


@pytest.mark.django_db
def test_command_checks_by_default_and_saves_with_commit(merchants, tmp_path):
    from django.core.management import call_command

    path = tmp_path / "teile.csv"
    path.write_bytes(csv_file(row(merchants[0])).getvalue())
    out = io.StringIO()
    call_command("import_catalogue", str(path), stdout=out)
    assert "1 neu" in out.getvalue()
    assert not Part.objects.exists()
    call_command("import_catalogue", str(path), "--commit", stdout=out)
    assert Part.objects.filter(slug="ip13-display-oled").exists()


@pytest.mark.django_db
def test_command_fails_on_errors(merchants, tmp_path):
    from django.core.management import CommandError, call_command

    path = tmp_path / "teile.csv"
    path.write_bytes(csv_file(row(merchants[0], bewertung="9")).getvalue())
    with pytest.raises(CommandError, match="Zeile 2"):
        call_command("import_catalogue", str(path), "--commit", stdout=io.StringIO())
    assert not Part.objects.exists()


@pytest.mark.django_db
def test_the_template_example_imports_once_a_merchant_is_filled_in(merchants):
    from catalog.importer import template_csv

    text = template_csv().replace("Name wie im Admin", merchants[0].name)
    result = import_catalogue(io.BytesIO(text.encode("utf-8")), commit=True)
    assert result.errors == []
    assert Part.objects.get().specs.count() == 2
