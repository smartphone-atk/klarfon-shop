from django.urls import path

from .views import LegalPageView, SitemapDataView

urlpatterns = [
    path("legal/<slug:slug>/", LegalPageView.as_view(), name="legal-page"),
    path("sitemap/", SitemapDataView.as_view(), name="sitemap-data"),
]
