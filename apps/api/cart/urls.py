from django.urls import path

from .views import CartLinesView, CartLineView, CartView

urlpatterns = [
    path("cart/", CartView.as_view(), name="cart"),
    path("cart/lines/", CartLinesView.as_view(), name="cart-lines"),
    path("cart/lines/<slug:slug>/", CartLineView.as_view(), name="cart-line"),
]
