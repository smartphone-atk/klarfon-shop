import datetime as dt
import sys

import boto3
import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from moto import mock_aws

from ops import backup

BUCKET = "klarfon-backups-test"


@pytest.mark.parametrize(
    "key,deleted",
    [
        ("db/2026/10/klarfon-20261027-020000.dump.age", False),  # yesterday
        ("db/2026/09/klarfon-20260923-020000.dump.age", False),  # 35 days old
        ("db/2026/09/klarfon-20260922-020000.dump.age", True),  # 36 days old
        ("db/2026/09/klarfon-20260901-020000.dump.age", False),  # first of month: kept
        ("db/2024/01/klarfon-20240101-020000.dump.age", False),
        ("db/2024/01/klarfon-20240115-020000.dump.age", True),
        ("db/README.txt", False),  # not ours: never touched
    ],
)
def test_retention_keeps_35_days_and_every_first_of_month(key, deleted):
    today = dt.date(2026, 10, 28)
    assert (key in backup.keys_to_delete([key], today, keep_days=35)) is deleted


def test_backup_key_is_dated():
    now = dt.datetime(2026, 10, 28, 2, 0, 5)
    assert backup.backup_key(now) == "db/2026/10/klarfon-20261028-020005.dump.age"


def test_dump_command_keeps_the_password_out_of_the_arguments():
    secret = "-".join(["only", "for", "tests"])
    db = {
        "NAME": "klarfon",
        "USER": "klarfon",
        "PASSWORD": secret,
        "HOST": "db.internal",
        "PORT": "5432",
    }
    argv, env = backup.dump_command(db)
    assert argv[-1] == "klarfon" and "--host=db.internal" in argv
    assert argv[0] == "pg_dump" and "--format=custom" in argv
    assert not any(secret in a for a in argv)
    assert env["PGPASSWORD"] == secret


def test_encrypt_command_uses_the_public_key(settings):
    settings.BACKUP_AGE_RECIPIENT = "age1publickeyfortests"
    assert backup.encrypt_command() == ["age", "--encrypt", "-r", "age1publickeyfortests"]


@pytest.fixture
def backup_bucket(settings, monkeypatch):
    settings.BACKUP_BUCKET = BUCKET
    settings.BACKUP_AGE_RECIPIENT = "age1publickeyfortests"
    settings.S3_REGION = "eu-central-1"
    settings.S3_ENDPOINT_URL = ""
    settings.S3_ACCESS_KEY_ID = "test-access"
    settings.S3_SECRET_ACCESS_KEY = "test-secret"
    settings.TEAM_ALERT_EMAIL = "team@klarfon.example"
    monkeypatch.setattr(
        backup,
        "encrypt_command",
        lambda: [sys.executable, "-c", "import sys; sys.stdout.write('ENC:' + sys.stdin.read())"],
    )
    with mock_aws():
        s3 = boto3.client("s3", region_name="eu-central-1")
        s3.create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"}
        )
        yield s3


def fake_dump(code=0, output="DUMP"):
    script = f"import sys; sys.stdout.write({output!r}); sys.exit({code})"
    return lambda: ([sys.executable, "-c", script], {})


def objects(s3):
    return {
        o["Key"]: s3.get_object(Bucket=BUCKET, Key=o["Key"])["Body"].read()
        for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])
    }


@pytest.mark.django_db
def test_backup_uploads_the_encrypted_dump_and_prunes_old_ones(backup_bucket, monkeypatch):
    monkeypatch.setattr(backup, "dump_command", fake_dump())
    old = "db/2020/01/klarfon-20200115-020000.dump.age"
    monthly = "db/2020/02/klarfon-20200201-020000.dump.age"
    for key in (old, monthly):
        backup_bucket.put_object(Bucket=BUCKET, Key=key, Body=b"old")
    call_command("backup_database")
    stored = objects(backup_bucket)
    new = [k for k in stored if k not in (old, monthly)]
    assert len(new) == 1 and stored[new[0]] == b"ENC:DUMP"
    assert old not in stored and monthly in stored
    assert mail.outbox == []


@pytest.mark.django_db
def test_failed_dump_alerts_and_leaves_no_partial_file(
    backup_bucket, monkeypatch, django_capture_on_commit_callbacks
):
    monkeypatch.setattr(backup, "dump_command", fake_dump(code=1, output="PART"))
    with django_capture_on_commit_callbacks(execute=True), pytest.raises(CommandError):
        call_command("backup_database")
    assert objects(backup_bucket) == {}
    assert [m.to for m in mail.outbox] == [["team@klarfon.example"]]
    assert "Backup" in mail.outbox[0].subject


@pytest.mark.django_db
def test_backup_refuses_to_run_without_encryption_key(backup_bucket, settings, monkeypatch):
    monkeypatch.setattr(backup, "dump_command", fake_dump())
    settings.BACKUP_AGE_RECIPIENT = ""
    with pytest.raises(CommandError):
        call_command("backup_database")
    assert objects(backup_bucket) == {}
