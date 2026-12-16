from django.urls import path

from .views import (
    ConfirmarPagoView,
    ModoPagoView,
    OrdenCancelarView,
    OrdenDetalleView,
    OrdenEstadoView,
    OrdenListCreateView,
    OrdenPagarView,
    WebhookWompiView,
)

urlpatterns = [
    path('ordenes/', OrdenListCreateView.as_view(), name='ordenes-lista'),
    path('ordenes/<int:pk>/', OrdenDetalleView.as_view(), name='orden-detalle'),
    path('ordenes/<int:pk>/estado/', OrdenEstadoView.as_view(), name='orden-estado'),
    path('ordenes/<int:pk>/cancelar/', OrdenCancelarView.as_view(), name='orden-cancelar'),
    path('ordenes/<int:pk>/pagar/', OrdenPagarView.as_view(), name='orden-pagar'),
    path('pagos/modo/', ModoPagoView.as_view(), name='pago-modo'),
    path('pagos/wompi/confirmar/', ConfirmarPagoView.as_view(), name='pago-confirmar'),
    path('webhooks/wompi/', WebhookWompiView.as_view(), name='webhook-wompi'),
]
