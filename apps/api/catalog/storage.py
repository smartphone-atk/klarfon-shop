"""Public media (product images) is the only media that is ever served. Its storage is
STORAGES["public"]: MEDIA_ROOT/public locally, the bucket prefix public/ in production
(ADR 0013). Invoices live in the default storage and never get a public URL."""

import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage, storages
from django.core.signals import setting_changed
from django.utils.functional import LazyObject, empty


class PublicMediaStorage(FileSystemStorage):
    @property
    def base_location(self):  # follow MEDIA_ROOT changes (tests)
        return os.path.join(settings.MEDIA_ROOT, "public")

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return f"{settings.PUBLIC_API_URL.rstrip('/')}/media/"


class _PublicStorage(LazyObject):
    def _setup(self):
        self._wrapped = storages["public"]


public_storage = _PublicStorage()


def _reset(*, setting, **kwargs):
    if setting == "STORAGES":
        public_storage._wrapped = empty


setting_changed.connect(_reset)


def get_public_storage():
    return public_storage
