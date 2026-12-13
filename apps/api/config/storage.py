"""Object storage (ADR 0013). One private bucket: invoices at the root, product images
under public/. Nothing gets a bucket URL; images are served by Django's /media/ view."""

from django.conf import settings
from storages.backends.s3 import S3Storage


class PrivateS3Storage(S3Storage):
    default_acl = None
    file_overwrite = False
    querystring_auth = True

    def url(self, name, *args, **kwargs):
        raise NotImplementedError("Private files are only served through checked views.")


class PublicS3Storage(PrivateS3Storage):
    location = "public"

    def url(self, name, *args, **kwargs):
        return f"{settings.PUBLIC_API_URL.rstrip('/')}/media/{name}"
