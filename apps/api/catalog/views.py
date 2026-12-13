from collections import OrderedDict

from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from merchants.ratelimit import limit
from pricing.services import sellable_parts

from .models import DeviceModel, Part, PartSlugAlias
from .serializers import DeviceSerializer, PartDetailSerializer, PartListSerializer


class PartPagination(PageNumberPagination):
    page_size = 24


class PartListView(ListAPIView):
    """Sellable parts, filterable by ?brand=, ?device= (with brand) and ?type=."""

    serializer_class = PartListSerializer
    pagination_class = PartPagination

    def _device_scope(self):
        qs = sellable_parts()
        params = self.request.query_params
        if brand := params.get("brand"):
            qs = qs.filter(devices__brand__slug=brand)
            if device := params.get("device"):
                qs = qs.filter(devices__slug=device, devices__brand__slug=brand)
        return qs

    def get_queryset(self):
        qs = self._device_scope()
        if part_type := self.request.query_params.get("type"):
            qs = qs.filter(part_type=part_type)
        return qs.distinct().order_by("title_de", "pk")

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        # Part types available for this brand/device, so the filter offers no empty choices.
        types = self._device_scope().values_list("part_type", flat=True).distinct()
        response.data["part_types"] = sorted(set(types))
        return response


class PartDetailView(RetrieveAPIView):
    """A part by its current slug, or by a former slug (the response shows the current one)."""

    serializer_class = PartDetailSerializer

    def get_object(self):
        slug = self.kwargs["slug"]
        part = Part.objects.filter(active=True, slug=slug).first()
        if part is None:
            alias = get_object_or_404(PartSlugAlias.objects.select_related("part"), slug=slug)
            part = alias.part
            if not part.active:
                raise Http404
        return part


class BrandListView(APIView):
    """Brands and models that currently have sellable parts, for navigation."""

    def get(self, request):
        models = (
            DeviceModel.objects.filter(parts__in=sellable_parts())
            .annotate(part_count=Count("parts", distinct=True))
            .select_related("brand")
            .order_by("brand__name", "name")
        )
        brands = OrderedDict()
        for m in models:
            entry = brands.setdefault(
                m.brand_id, {"slug": m.brand.slug, "name": m.brand.name, "models": []}
            )
            entry["models"].append({"slug": m.slug, "name": m.name, "part_count": m.part_count})
        return Response(list(brands.values()))


class DeviceDetailView(RetrieveAPIView):
    serializer_class = DeviceSerializer

    def get_object(self):
        return get_object_or_404(
            DeviceModel.objects.select_related("brand"),
            brand__slug=self.kwargs["brand"],
            slug=self.kwargs["slug"],
        )


SEARCH_MIN_LENGTH = 2


class SearchView(APIView):
    """GET /search/?q= — devices and sellable parts whose names contain every word."""

    @method_decorator(limit("SEARCH_RATE", "search", json=True))
    def get(self, request):
        query = request.query_params.get("q", "").strip()[:80]
        words = query.split()
        if len(query) < SEARCH_MIN_LENGTH or not words:
            return Response({"query": query, "devices": [], "parts": []})
        devices = DeviceModel.objects.select_related("brand")
        parts = sellable_parts()
        for word in words:
            devices = devices.filter(Q(name__icontains=word) | Q(brand__name__icontains=word))
            parts = parts.filter(
                Q(title_de__icontains=word)
                | Q(devices__name__icontains=word)
                | Q(devices__brand__name__icontains=word)
            )
        parts = Part.objects.filter(pk__in=parts.values("pk")).order_by("title_de", "pk")
        devices = devices.order_by("brand__name", "name")
        return Response(
            {
                "query": query,
                "devices": DeviceSerializer(devices[:10], many=True).data,
                "parts": PartListSerializer(parts[:24], many=True).data,
            }
        )
