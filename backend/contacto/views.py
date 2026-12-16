from django.db import IntegrityError
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .serializers import MensajeContactoSerializer, SuscriptorSerializer


class FormularioPublicoView(APIView):
    """Base para formularios públicos: sin login y con límite de envíos por IP."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'formularios_publicos'


class ContactoView(FormularioPublicoView):
    @extend_schema(
        request=MensajeContactoSerializer,
        responses={201: inline_serializer('ContactoRespuesta', {
            'id': serializers.IntegerField(),
            'confirmacion': serializers.CharField(),
        })},
    )
    def post(self, request):
        serializer = MensajeContactoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mensaje = serializer.save()
        return Response(
            {'id': mensaje.id, 'confirmacion': 'Recibimos tu mensaje. Te responderemos pronto.'},
            status=status.HTTP_201_CREATED,
        )


class NewsletterView(FormularioPublicoView):
    @extend_schema(
        request=SuscriptorSerializer,
        responses={201: inline_serializer('NewsletterRespuesta', {'confirmacion': serializers.CharField()})},
    )
    def post(self, request):
        serializer = SuscriptorSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            serializer.save()
        except IntegrityError:
            # Dos envíos simultáneos del mismo correo: el unique de la BD gana.
            return Response(
                {'correo': ['Este correo ya está suscrito al newsletter.']},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {'confirmacion': '¡Listo! Te suscribiste al newsletter de Worven.'},
            status=status.HTTP_201_CREATED,
        )
