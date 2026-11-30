from datetime import timedelta
from decimal import Decimal
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from apps.asistencias_app.services import reabrir_asistencia, registrar_ingreso, registrar_salida
from apps.empleados_app.models import Empleado, Rol
from cuentas.models import Usuario
from .forms import RegistrarServicioForm
from .models import Servicio, ServicioRealizado


@override_settings(
    SECURE_SSL_REDIRECT=False,
    STORAGES={
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        }
    },
)
class RegistrarServicioTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_superuser(
            "admin", "admin@example.test", "Temporal-segura-298!"
        )
        cuenta = Usuario.objects.create_user(
            "maria", "maria@example.test", "Temporal-segura-298!",
            is_active=True, estado=Usuario.Estado.APROBADO,
        )
        self.empleado = Empleado.objects.create(
            usuario=cuenta,
            rol=Rol.objects.get(nombre_rol=Rol.EMPLEADO),
            nombre="María",
            apellido="López",
            dni="30111222",
            telefono="3871234567",
        )
        self.facial = Servicio.objects.create(
            nombre_servicio="Limpieza facial", descripcion="Prueba", precio=Decimal("8000")
        )

    def crear_servicio(self, nombre):
        self.client.force_login(self.admin)
        return self.client.post(
            reverse("operaciones:servicio_crear"),
            {"nombre_servicio": nombre, "descripcion": "Prueba", "precio": "100"},
        )

    def test_no_se_repite_el_nombre_de_un_servicio_habilitado(self):
        respuesta = self.crear_servicio("  LIMPIEZA FACIAL ")
        self.assertContains(respuesta, "Ya existe un servicio habilitado con ese nombre.")
        self.assertEqual(Servicio.objects.count(), 1)

    def test_se_repite_el_nombre_de_un_servicio_inhabilitado(self):
        url = reverse("operaciones:servicio_eliminar", args=[self.facial.pk])
        self.client.force_login(self.admin)
        self.client.post(url)
        self.assertRedirects(
            self.crear_servicio("Limpieza facial"), reverse("operaciones:servicios")
        )
        # El anterior ya no se puede volver a habilitar mientras el nuevo lo esté.
        respuesta = self.client.post(url, follow=True)
        self.assertContains(respuesta, "No se puede habilitar")
        self.facial.refresh_from_db()
        self.assertFalse(self.facial.activo)

    def test_solo_se_inhabilita_un_realizado_con_la_asistencia_en_curso(self):
        asistencia = registrar_ingreso(self.empleado)
        realizado = ServicioRealizado.objects.create(
            empleado=self.empleado, Registro_asistencia=asistencia, servicio=self.facial,
            fecha_hora=asistencia.fecha_hora_ingreso, monto_servicio=Decimal("8000"),
        )
        registrar_salida(self.empleado)
        self.client.force_login(self.admin)
        url = reverse("operaciones:realizado_estado", args=[realizado.pk])

        respuesta = self.client.post(url, follow=True)
        self.assertContains(respuesta, "No se puede inhabilitar")
        realizado.refresh_from_db()
        self.assertTrue(realizado.activo)

        reabrir_asistencia(self.empleado)
        self.client.post(url)
        realizado.refresh_from_db()
        self.assertFalse(realizado.activo)

    def test_resumen_de_servicios_realizados(self):
        otro = Servicio.objects.create(
            nombre_servicio="Manicura", descripcion="Prueba", precio=Decimal("100")
        )
        ahora = timezone.now()
        for servicio, monto, dias, activo in (
            (self.facial, "1000", 0, True),
            (otro, "500", 29, True),
            (self.facial, "300", 45, True),
            (self.facial, "900", 0, False),
        ):
            ServicioRealizado.objects.create(
                empleado=self.empleado, servicio=servicio, activo=activo,
                fecha_hora=ahora - timedelta(days=dias), monto_servicio=Decimal(monto),
            )
        self.client.force_login(self.admin)
        url = reverse("operaciones:realizados")

        def resumen(**parametros):
            datos = self.client.get(url, parametros).context["resumen"]
            return datos["cantidad"], datos["total"], datos["comisiones"]

        # Sin filtros: últimos 30 días. Ordenar no cuenta como filtrar.
        self.assertEqual(resumen(), (2, Decimal("1500"), Decimal("600")))
        self.assertEqual(resumen(orden="fecha"), (2, Decimal("1500"), Decimal("600")))
        # Con filtros: todo lo que coincide, sin límite de días ni inhabilitados.
        self.assertEqual(resumen(servicio=self.facial.pk), (2, Decimal("1300"), Decimal("520")))
        self.assertEqual(resumen(q="manicura"), (1, Decimal("500"), Decimal("200")))
        viejo = timezone.localtime(ahora - timedelta(days=45)).date().isoformat()
        self.assertEqual(resumen(desde=viejo, hasta=viejo), (1, Decimal("300"), Decimal("120")))
        self.assertEqual(resumen(estado="inhabilitado"), (0, 0, 0))

    def test_el_filtro_solo_ofrece_servicios_habilitados(self):
        Servicio.objects.create(
            nombre_servicio="Retirado", descripcion="Prueba", precio=Decimal("100"), activo=False
        )
        self.client.force_login(self.admin)
        respuesta = self.client.get(reverse("operaciones:realizados"))
        filtro = next(f for f in respuesta.context["filtros_ui"] if f["param"] == "servicio")
        self.assertEqual([o["etiqueta"] for o in filtro["opciones"]], ["Limpieza facial"])

    def test_la_lista_de_servicios_pagina_de_a_20_y_filtra_por_estado(self):
        for numero in range(24):
            Servicio.objects.create(
                nombre_servicio=f"Servicio {numero:02}", descripcion="Prueba",
                precio=Decimal("100"), activo=numero >= 2,
            )
        self.client.force_login(self.admin)
        url = reverse("operaciones:servicios")

        primera = self.client.get(url)
        self.assertEqual(len(primera.context["filas"]), 20)
        self.assertContains(primera, "Siguiente")
        segunda = self.client.get(url, {"page": 2})
        self.assertEqual(len(segunda.context["filas"]), 5)
        self.assertContains(segunda, "Anterior")

        for estado, cantidad in (("habilitado", 23), ("inhabilitado", 2)):
            respuesta = self.client.get(url, {"estado": estado})
            self.assertEqual(respuesta.context["paginator"].count, cantidad)
        # El filtro se conserva al cambiar de página.
        self.assertContains(
            self.client.get(url, {"estado": "habilitado"}), "?estado=habilitado&page=2"
        )

    def test_de_un_realizado_solo_se_edita_la_observacion(self):
        asistencia = registrar_ingreso(self.empleado)
        otro = Servicio.objects.create(
            nombre_servicio="Manicura", descripcion="Prueba", precio=Decimal("100")
        )
        realizado = ServicioRealizado.objects.create(
            empleado=self.empleado, Registro_asistencia=asistencia, servicio=self.facial,
            fecha_hora=asistencia.fecha_hora_ingreso, monto_servicio=Decimal("8000"),
        )
        self.client.force_login(self.admin)
        url = reverse("operaciones:realizado_editar", args=[realizado.pk])

        self.client.post(url, {"servicio": otro.pk, "observacion": "Piel sensible"})

        realizado.refresh_from_db()
        self.assertEqual(realizado.observacion, "Piel sensible")
        self.assertEqual(realizado.servicio, self.facial)
        self.assertEqual(realizado.monto_servicio, Decimal("8000"))
        formulario = self.client.get(url)
        self.assertEqual(list(formulario.context["form"].fields), ["observacion"])
        self.assertNotContains(formulario, "<select")
        self.assertContains(formulario, "<dd>Limpieza facial</dd>")
        self.assertContains(formulario, "<dd>María López</dd>")
        admin = reverse("admin:servicios_app_serviciorealizado_change", args=[realizado.pk])
        self.assertNotContains(self.client.get(admin), 'name="servicio"')
        lista = self.client.get(reverse("operaciones:realizados"))
        self.assertContains(lista, 'title="Editar observación"')

    def opciones(self):
        return list(RegistrarServicioForm().fields["empleado"].queryset)

    def test_empleado_sin_asistencias_no_aparece(self):
        self.assertEqual(self.opciones(), [])

    def test_empleado_con_asistencia_en_curso_aparece(self):
        registrar_ingreso(self.empleado)
        self.assertEqual(self.opciones(), [self.empleado])

    def test_empleado_con_salida_registrada_no_aparece(self):
        registrar_ingreso(self.empleado)
        registrar_salida(self.empleado)
        self.assertEqual(self.opciones(), [])

    def test_empleado_con_asistencia_borrada_no_aparece(self):
        # El caso reportado: ingreso, salida y después se borra la asistencia.
        asistencia = registrar_ingreso(self.empleado)
        registrar_salida(self.empleado)
        asistencia.delete()
        self.assertEqual(self.opciones(), [])

    def test_enviar_empleado_sin_asistencia_muestra_error_y_no_guarda(self):
        self.client.force_login(self.admin)
        respuesta = self.client.post(
            reverse("operaciones:realizado_crear"),
            {"empleado": self.empleado.pk, "servicio": self.facial.pk},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].errors)
        self.assertFalse(ServicioRealizado.objects.exists())

    def test_registrar_toma_precio_y_asistencia_abierta(self):
        asistencia = registrar_ingreso(self.empleado)
        self.client.force_login(self.admin)
        respuesta = self.client.post(
            reverse("operaciones:realizado_crear"),
            {"empleado": self.empleado.pk, "servicio": self.facial.pk, "observacion": ""},
        )
        self.assertRedirects(respuesta, reverse("operaciones:realizados"))
        realizado = ServicioRealizado.objects.get()
        self.assertEqual(realizado.monto_servicio, Decimal("8000.00"))
        self.assertEqual(realizado.Registro_asistencia, asistencia)
        self.assertEqual(realizado.empleado, self.empleado)
