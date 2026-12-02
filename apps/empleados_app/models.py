from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models, transaction


class Rol(models.Model):

    ADMINISTRADOR ="Administrador"
    EMPLEADO ="Empleado"

    nombre_rol = models.CharField(max_length=50, unique=True)
    descripcion = models.CharField(max_length=100)

    class Meta:
        db_table = "roles"
        ordering = ["nombre_rol"]
        verbose_name = "rol"
        verbose_name_plural = "roles"

    def __str__(self):
        return self.nombre_rol

    @property
    def es_administrador(self):
        return self.nombre_rol == self.ADMINISTRADOR


class Empleado(models.Model):

    ESPECIALIDADES = [
        ("Manicurista", "Manicurista"),
        ("Peluquería", "Peluquería"),
        ("Masajista", "Masajista"),
        ("Cosmetología", "Cosmetología"),
        ("Lashista", "Lashista"),
    ]

    activo = models.BooleanField(default=True)

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="empleado",
    )

    rol = models.ForeignKey(
        Rol,
        on_delete=models.PROTECT,
        related_name="empleados",
    )

    nombre = models.CharField(max_length=50)
    apellido = models.CharField(max_length=50)
    dni = models.CharField(
        max_length=10,
        unique=True,
        validators=[
            RegexValidator(
                regex=r"^\d{7,8}$",
                message="El DNI debe contener entre 7 y 8 digitos, solo números.",
            )
        ],
    )

    telefono = models.CharField(
        max_length=20,
        validators=[
            RegexValidator(
                regex=r"^[0-9]{6,20}$",
                message="Ingresá un teléfono válido: solo se permiten números (entre 6 y 20 dígitos)."            )
        ],
    )
    direccion = models.CharField(max_length=100, blank=True)
    foto_empleado = models.CharField(max_length=100, blank=True)
    especialidad = models.CharField(
        max_length=100, blank=True, choices=ESPECIALIDADES
    )

    class Meta:
        db_table = "empleados"
        ordering = ["apellido", "nombre"]
        verbose_name = "empleado"
        verbose_name_plural = "empleados"

    def __str__(self):
        return f"{self.nombre} {self.apellido}"

    @classmethod
    def que_atienden(cls):
        """Empleados que registran asistencias, servicios y liquidaciones.

        Los administradores y superusuarios quedan afuera.
        """
        return cls.objects.exclude(rol__nombre_rol=Rol.ADMINISTRADOR).exclude(
            usuario__is_superuser=True
        )

    def save(self, *args, **kwargs):
        with transaction.atomic():
            super().save(*args, **kwargs)
            usuario = self.usuario 
            if usuario.is_active != self.activo:
                usuario.is_active = self.activo
                if self.activo:
                    usuario.estado = usuario.Estado.APROBADO
                usuario.save(update_fields=["is_active", "estado"])