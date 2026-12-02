from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("empleados_app", "0008_administradores_sin_superusuario"),
    ]

    operations = [
        migrations.AlterField(
            model_name="empleado",
            name="especialidad",
            field=models.CharField(
                blank=True,
                choices=[
                    ("Manicurista", "Manicurista"),
                    ("Peluquería", "Peluquería"),
                    ("Masajista", "Masajista"),
                    ("Cosmetología", "Cosmetología"),
                    ("Lashista", "Lashista"),
                ],
                max_length=100,
            ),
        ),
    ]
