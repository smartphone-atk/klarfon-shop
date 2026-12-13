import hashlib
import secrets

from django.conf import settings
from django.db.models import Q

from orders.models import ShippingPolicy
from pricing.services import select_offer

from .models import Cart, CartLine

CART_COOKIE = "klarfon_cart"
MAX_QTY = 20
COOKIE_MAX_AGE = 60 * 60 * 24 * 30


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def get_cart(request):
    token = request.COOKIES.get(CART_COOKIE)
    if not token:
        return None
    return Cart.objects.filter(token_hash=_hash(token)).first()


def get_or_create_cart(request):
    """Return (cart, new_token). new_token is set only when a cookie must be issued."""
    cart = get_cart(request)
    if cart is not None:
        return cart, None
    token = secrets.token_urlsafe(32)
    return Cart.objects.create(token_hash=_hash(token)), token


def set_cart_cookie(response, token):
    response.set_cookie(
        CART_COOKIE,
        token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="Lax",
        secure=settings.CART_COOKIE_SECURE,
        path="/",
    )


def is_available(part, qty):
    return part.active and select_offer(part, qty) is not None


def summarize(cart):
    """Cart contents with current prices. Unavailable lines are shown but not charged."""
    lines = []
    items = 0
    ready = cart is not None
    for line in cart.lines.select_related("part").order_by("pk") if cart else []:
        available = is_available(line.part, line.qty)
        line_total = line.part.sale_price_gross_cents * line.qty
        if available:
            items += line_total
        else:
            ready = False
        lines.append(
            {
                "slug": line.part.slug,
                "title": line.part.title_de,
                "qty": line.qty,
                "unit_gross_cents": line.part.sale_price_gross_cents,
                "line_gross_cents": line_total,
                "available": available,
            }
        )
    shipping = ShippingPolicy.current().shipping_for(items)
    return {
        "lines": lines,
        "items_gross_cents": items,
        "shipping_cents": shipping,
        "total_cents": items + shipping,
        "checkout_ready": ready and bool(lines),
    }


def clear_for_order(order):
    """A paid order takes its parts out of the cart it was placed from, also when that
    cart has moved on to a newer pending order. Parts added later stay."""
    carts = Q(cart__order=order)
    if order.cart_id:
        carts |= Q(cart_id=order.cart_id)
    parts = order.lines.values_list("part_id", flat=True)
    CartLine.objects.filter(carts, part_id__in=parts).delete()
