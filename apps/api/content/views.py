from django.http import Http404
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Brand, DeviceModel
from pricing.services import sellable_parts

from .models import LegalPage, current


class LegalPageView(APIView):
    def get(self, request, slug):
        version = current(slug)
        if version is None:
            raise Http404
        return Response(
            {
                "slug": slug,
                "title": version.title,
                "version": version.number,
                "effective_from": version.effective_from,
                "html": version.html,
            }
        )


class SitemapDataView(APIView):
    """Everything the storefront may list in sitemap.xml: indexable pages only."""

    def get(self, request):
        parts = sellable_parts().order_by("slug").values("slug", "updated_at")
        devices = (
            DeviceModel.objects.filter(parts__in=sellable_parts())
            .select_related("brand")
            .distinct()
            .order_by("brand__slug", "slug")
        )
        brands = (
            Brand.objects.filter(models__parts__in=sellable_parts())
            .distinct()
            .order_by("slug")
            .values_list("slug", flat=True)
        )
        legal = [p.slug for p in LegalPage.objects.order_by("slug") if p.current_version()]
        return Response(
            {
                "parts": list(parts),
                "brands": list(brands),
                "devices": [{"brand": d.brand.slug, "slug": d.slug} for d in devices],
                "legal": legal,
            }
        )
