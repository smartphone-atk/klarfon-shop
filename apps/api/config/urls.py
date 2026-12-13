from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path

from catalog.media import public_media

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("haendler/", include("merchants.urls")),
    re_path(r"^media/(?P<path>.+)$", public_media, name="public-media"),
    path("api/v1/", include("content.urls")),
    path("api/v1/", include("withdrawals.urls")),
    path("api/v1/", include("catalog.urls")),
    path("api/v1/", include("payments.urls")),
    path("api/v1/", include("cart.urls")),
    path("api/v1/", include("orders.urls")),
    path("api/v1/", include("invoicing.urls")),
]
