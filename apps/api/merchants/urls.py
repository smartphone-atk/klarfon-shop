from django.urls import path

from .views import fulfilment_page, return_page

urlpatterns = [
    path("auftrag/<str:token>/", fulfilment_page, name="merchant-fulfilment"),
    path("ruecksendung/<str:token>/", return_page, name="merchant-return"),
]
