from django.urls import path

from . import views

app_name = 'liquidity'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
]
