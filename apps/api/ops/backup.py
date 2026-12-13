"""Nightly encrypted database dump to the backup bucket (ADR 0013).

pg_dump -> age (public key only) -> upload, streamed without temporary files.
"""

import datetime as dt
import logging
import os
import re
import subprocess
import tempfile

import boto3
from django.conf import settings
from django.utils import timezone

log = logging.getLogger(__name__)

KEY_RE = re.compile(r"^db/\d{4}/\d{2}/klarfon-(\d{8})-\d{6}\.dump\.age$")


class BackupFailed(Exception):
    pass


def backup_key(now):
    return f"db/{now:%Y/%m}/klarfon-{now:%Y%m%d-%H%M%S}.dump.age"


def keys_to_delete(keys, today, keep_days):
    """Daily dumps older than keep_days go; the first dump of each month stays."""
    doomed = []
    for key in keys:
        match = KEY_RE.match(key)
        if not match:
            continue
        day = dt.datetime.strptime(match.group(1), "%Y%m%d").date()
        if day.day != 1 and (today - day).days > keep_days:
            doomed.append(key)
    return doomed


def dump_command(db=None):
    db = db or settings.DATABASES["default"]
    argv = ["pg_dump", "--format=custom", "--no-owner", "--no-privileges"]
    for flag, value in (("--host", db.get("HOST")), ("--port", db.get("PORT"))):
        if value:
            argv.append(f"{flag}={value}")
    argv += [f"--username={db['USER']}", db["NAME"]]
    # The password goes through the environment, never the process list.
    return argv, {"PGPASSWORD": str(db.get("PASSWORD") or "")}


def encrypt_command():
    return ["age", "--encrypt", "-r", settings.BACKUP_AGE_RECIPIENT]


def s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT_URL or None,
        region_name=settings.S3_REGION or None,
        aws_access_key_id=settings.S3_ACCESS_KEY_ID,
        aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
    )


def run_backup(now=None):
    """Returns the uploaded key. Raises BackupFailed and removes any partial upload."""
    if not settings.BACKUP_BUCKET or not settings.BACKUP_AGE_RECIPIENT:
        raise BackupFailed("BACKUP_BUCKET and BACKUP_AGE_RECIPIENT must be set.")
    now = now or timezone.localtime()
    key = backup_key(now)
    s3 = s3_client()
    dump_argv, dump_env = dump_command()
    with tempfile.TemporaryFile() as dump_log, tempfile.TemporaryFile() as enc_log:
        # Fixed argument lists from settings, no shell: nothing user-supplied.
        dump = subprocess.Popen(  # noqa: S603
            dump_argv, stdout=subprocess.PIPE, stderr=dump_log, env={**os.environ, **dump_env}
        )
        enc = subprocess.Popen(  # noqa: S603
            encrypt_command(), stdin=dump.stdout, stdout=subprocess.PIPE, stderr=enc_log
        )
        dump.stdout.close()  # age sees EOF when pg_dump ends
        try:
            s3.upload_fileobj(enc.stdout, settings.BACKUP_BUCKET, key)
        except Exception as exc:
            dump.kill()
            enc.kill()
            raise BackupFailed(f"Upload failed: {exc.__class__.__name__}") from exc
        finally:
            dump.wait()
            enc.wait()
        if dump.returncode or enc.returncode:
            s3.delete_object(Bucket=settings.BACKUP_BUCKET, Key=key)
            raise BackupFailed(
                f"pg_dump exit {dump.returncode}, age exit {enc.returncode}\n"
                f"{_tail(dump_log)}\n{_tail(enc_log)}"
            )
    prune(s3, now.date())
    return key


def _tail(fh):
    fh.seek(0)
    return fh.read().decode(errors="replace")[-500:]


def prune(s3, today):
    keys = []
    for page in s3.get_paginator("list_objects_v2").paginate(
        Bucket=settings.BACKUP_BUCKET, Prefix="db/"
    ):
        keys += [o["Key"] for o in page.get("Contents", [])]
    for key in keys_to_delete(keys, today, settings.BACKUP_KEEP_DAYS):
        s3.delete_object(Bucket=settings.BACKUP_BUCKET, Key=key)
        log.info("Backup pruned: %s", key)
