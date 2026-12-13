from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Part

from .models import CartLine
from .services import (
    MAX_QTY,
    get_cart,
    get_or_create_cart,
    is_available,
    set_cart_cookie,
    summarize,
)


class AddLineSerializer(serializers.Serializer):
    slug = serializers.SlugField()
    qty = serializers.IntegerField(min_value=1, max_value=MAX_QTY)


class SetQtySerializer(serializers.Serializer):
    qty = serializers.IntegerField(min_value=1, max_value=MAX_QTY)


def _respond(cart, token=None):
    response = Response(summarize(cart))
    if token:
        set_cart_cookie(response, token)
    return response


def _not_available():
    return Response({"detail": "Not available in this quantity."}, status=400)


class CartView(APIView):
    def get(self, request):
        return _respond(get_cart(request))


class CartLinesView(APIView):
    def post(self, request):
        data = AddLineSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        part = Part.objects.filter(active=True, slug=data.validated_data["slug"]).first()
        if part is None:
            return Response({"detail": "Unknown part."}, status=400)
        cart, token = get_or_create_cart(request)
        line = cart.lines.filter(part=part).first()
        qty = (line.qty if line else 0) + data.validated_data["qty"]
        if qty > MAX_QTY or not is_available(part, qty):
            if token:  # do not leave an empty cart behind for a rejected first add
                cart.delete()
            return _not_available()
        CartLine.objects.update_or_create(cart=cart, part=part, defaults={"qty": qty})
        return _respond(cart, token)


class CartLineView(APIView):
    def _line(self, request, slug):
        cart = get_cart(request)
        line = cart.lines.filter(part__slug=slug).select_related("part").first() if cart else None
        return cart, line

    def patch(self, request, slug):
        data = SetQtySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        cart, line = self._line(request, slug)
        if line is None:
            return Response({"detail": "Not in cart."}, status=404)
        if not is_available(line.part, data.validated_data["qty"]):
            return _not_available()
        line.qty = data.validated_data["qty"]
        line.save(update_fields=["qty"])
        return _respond(cart)

    def delete(self, request, slug):
        cart, line = self._line(request, slug)
        if line is not None:
            line.delete()
        return _respond(cart)
