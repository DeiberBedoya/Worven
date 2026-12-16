from rest_framework import serializers

from .models import MensajeContacto, Suscriptor


class MensajeContactoSerializer(serializers.ModelSerializer):
    class Meta:
        model = MensajeContacto
        fields = ('nombre', 'correo', 'mensaje')

    def validate_nombre(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError('El nombre es obligatorio.')
        return valor

    def validate_mensaje(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError('El mensaje es obligatorio.')
        return valor

    def validate_correo(self, valor):
        return valor.strip().lower()


class SuscriptorSerializer(serializers.ModelSerializer):
    # Se valida a mano (y no con el UniqueValidator automático) para comparar
    # el correo ya normalizado y devolver un mensaje en español.
    correo = serializers.EmailField()

    class Meta:
        model = Suscriptor
        fields = ('correo',)

    def validate_correo(self, valor):
        valor = valor.strip().lower()
        if Suscriptor.objects.filter(correo__iexact=valor).exists():
            raise serializers.ValidationError('Este correo ya está suscrito al newsletter.')
        return valor
