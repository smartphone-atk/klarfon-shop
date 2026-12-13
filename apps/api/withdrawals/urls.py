from django.urls import path

from .views import WithdrawalView

urlpatterns = [path("widerruf/", WithdrawalView.as_view(), name="withdrawal")]
