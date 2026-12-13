from django.http import Http404
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import GuestOrderSerializer
from .services import find_order_by_code


class GuestOrderView(APIView):
    """GET /orders/{number}/?code=... — the order page link sent to the customer."""

    def get(self, request, number):
        order = find_order_by_code(number, request.query_params.get("code", ""))
        if order is None:
            raise Http404
        return Response(GuestOrderSerializer(order).data)
