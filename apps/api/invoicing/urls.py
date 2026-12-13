from django.urls import path

from .views import guest_invoice

urlpatterns = [
    path("orders/<str:number>/rechnung/", guest_invoice, name="guest-invoice"),
]
