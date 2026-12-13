# 0013 Files on object storage, backups and restore

Status: accepted. Date: 2026-10-28.

## Files
- Render disks attach to one instance, block zero-downtime deploys and are not
  available to cron jobs. Product images and invoice PDFs therefore live on
  S3-compatible object storage: Hetzner Object Storage (Germany), one private bucket.
- `django-storages` S3 backend (1.14.6; its classifiers end at Django 5.1, the S3 code
  only uses the stable Storage API and is covered by our tests with moto). Product
  images use the prefix `public/`, invoices `invoices/`. Nothing is public in the
  bucket: images are still served by Django's `/media/` view, which only reads
  `public/`, so invoices can never leak through a URL.
- Locally and in tests the file system is used; setting `S3_BUCKET` switches to object
  storage.
- boto3 sends new checksum headers by default that some S3-compatible services reject;
  `AWS_REQUEST_CHECKSUM_CALCULATION=WHEN_REQUIRED` and
  `AWS_RESPONSE_CHECKSUM_VALIDATION=WHEN_REQUIRED` are set. Whether Hetzner needs
  this is unverified; it is harmless if not.

## Database backups
- Render's point-in-time recovery (3 days on Hobby, 7 on Pro) is the first line.
- Own nightly copy outside Render: a cron job runs `pg_dump -Fc`, encrypts it with
  `age` to a public key (the private key never touches a server) and uploads it to a
  separate backup bucket. Kept: every dump for 35 days, plus the dump of the first of
  each month without limit (invoices must be kept 10 years).
- Enable versioning on both buckets so a deleted or overwritten file can be restored
  (supported by Hetzner per their docs; to be confirmed when creating the buckets).
- Restore drill every quarter, written down in `docs/deployment.md`.
