from django.urls import path

from .views import CarritoItemDetalleView, CarritoItemsView, CarritoMeView

urlpatterns = [
    path('carritos/me/', CarritoMeView.as_view(), name='carrito-me'),
    path('carritos/items/', CarritoItemsView.as_view(), name='carrito-items'),
    path('carritos/items/<int:pk>/', CarritoItemDetalleView.as_view(), name='carrito-item-detalle'),
]
