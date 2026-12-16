from django.db import models


class MensajeContacto(models.Model):
    nombre = models.CharField(max_length=100)
    correo = models.EmailField()
    mensaje = models.TextField(max_length=2000)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'mensaje de contacto'
        verbose_name_plural = 'mensajes de contacto'
        ordering = ['-fecha']

    def __str__(self):
        return f'{self.nombre} <{self.correo}>'


class Suscriptor(models.Model):
    correo = models.EmailField(unique=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'suscriptor del newsletter'
        verbose_name_plural = 'suscriptores del newsletter'
        ordering = ['-fecha']

    def __str__(self):
        return self.correo
