from django.urls import path

from .views import GuestOrderView

urlpatterns = [
    path("orders/<str:number>/", GuestOrderView.as_view(), name="guest-order"),
]
