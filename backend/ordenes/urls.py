from django.urls import path

from .views import OrdenCancelarView, OrdenDetalleView, OrdenEstadoView, OrdenListCreateView

urlpatterns = [
    path('ordenes/', OrdenListCreateView.as_view(), name='ordenes-lista'),
    path('ordenes/<int:pk>/', OrdenDetalleView.as_view(), name='orden-detalle'),
    path('ordenes/<int:pk>/estado/', OrdenEstadoView.as_view(), name='orden-estado'),
    path('ordenes/<int:pk>/cancelar/', OrdenCancelarView.as_view(), name='orden-cancelar'),
]
