from django.urls import path

from .views import ContactoView, NewsletterView

urlpatterns = [
    path('contacto/', ContactoView.as_view(), name='contacto'),
    path('newsletter/', NewsletterView.as_view(), name='newsletter'),
]
