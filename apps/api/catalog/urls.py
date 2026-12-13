from django.urls import path

from .views import BrandListView, DeviceDetailView, PartDetailView, PartListView, SearchView

urlpatterns = [
    path("parts/", PartListView.as_view(), name="part-list"),
    path("parts/<slug:slug>/", PartDetailView.as_view(), name="part-detail"),
    path("brands/", BrandListView.as_view(), name="brand-list"),
    path("search/", SearchView.as_view(), name="search"),
    path("devices/<slug:brand>/<slug:slug>/", DeviceDetailView.as_view(), name="device-detail"),
]
