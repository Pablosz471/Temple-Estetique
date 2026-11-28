from django.utils import timezone


def fecha_hora(momento):
    return timezone.localtime(momento).strftime("%d/%m/%Y %H:%M")


class Estado(str):
    """Texto de la columna Estado: la tabla lo muestra como una etiqueta de color."""

    def __new__(cls, habilitado, si, no):
        estado = super().__new__(cls, si if habilitado else no)
        estado.habilitado = bool(habilitado)
        return estado
