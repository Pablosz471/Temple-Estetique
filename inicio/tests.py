from datetime import date, datetime
from django.urls import reverse
from django.utils import timezone
from inicio.estadisticas import graficos, graficos_de_empleado
from apps.asistencias_app.models import RegistroAsistencia
from apps.liquidaciones_app.models import RegistroMensual
from apps.pruebas import CLAVE, PruebaBase
from cuentas.models import Usuario

PANTALLAS_DE_ADMINISTRADOR = (
    "operaciones:servicios",
    "operaciones:servicio_crear",
    "operaciones:realizados",
    "operaciones:realizado_crear",
    "empleados:empleados",
    "empleados:empleado_crear",
    "asistencias:lista",
    "liquidaciones:lista",
    "auditoria:lista",
    "respaldos:lista",
)
PANTALLAS_DE_EMPLEADO = (
    "asistencias:mis_asistencias",
    "liquidaciones:mis_liquidaciones",
)


class GraficosTests(PruebaBase):
    def setUp(self):
        self.ana = self.crear_empleado("ana", "30111222")
        self.baja = self.crear_empleado("baja", "31111222")

    def en(self, realizado, anio, mes, dia):
        realizado.fecha_hora = timezone.make_aware(datetime(anio, mes, dia, 23, 30))
        realizado.save()

    def test_solo_cuentan_los_datos_habilitados_de_cada_periodo(self):
        hoy = date(2026, 3, 15)
        self.en(self.realizar(self.ana, "Corte", "1000"), 2026, 3, 1)
        self.en(self.realizar(self.ana, "Anulado", "500", activo=False), 2026, 3, 2)
        self.en(self.realizar(self.ana, "Viejo", "300"), 2025, 10, 31)
        self.en(self.realizar(self.ana, "Muy viejo", "900"), 2025, 9, 30)
        retirado = self.realizar(self.ana, "Retirado", "200")
        self.en(retirado, 2026, 3, 3)
        retirado.servicio.activo = False
        retirado.servicio.save()
        self.en(self.realizar(self.baja, "Color", "400"), 2026, 3, 4)
        self.baja.activo = False
        self.baja.save()

        datos = graficos(hoy)

        meses = datos["ingresos_por_mes"]
        self.assertEqual([m["etiqueta"] for m in meses], ["Oct", "Nov", "Dic", "Ene", "Feb", "Mar"])
        self.assertEqual([m["valor"] for m in meses], [300, 0, 0, 0, 0, 1600])
        self.assertEqual([m["porcentaje"] for m in meses], [19, 0, 0, 0, 0, 100])
        self.assertEqual(
            [s["etiqueta"] for s in datos["servicios_mas_realizados"]], ["Color", "Corte"]
        )
        self.assertEqual(
            [(e["etiqueta"], e["valor"]) for e in datos["servicios_por_empleado"]],
            [("ana Prueba", 2)],
        )

    def test_graficos_diarios_del_empleado(self):
        self.en(self.realizar(self.ana, "Corte", "1000"), 2026, 3, 15)
        self.en(self.realizar(self.ana, "Color", "500"), 2026, 3, 15)
        self.en(self.realizar(self.ana, "Peinado", "200"), 2026, 3, 9)
        self.en(self.realizar(self.ana, "Anulado", "900", activo=False), 2026, 3, 10)
        self.en(self.realizar(self.ana, "Viejo", "900"), 2026, 3, 8)
        self.en(self.realizar(self.baja, "Ajeno", "900"), 2026, 3, 15)

        datos = graficos_de_empleado(self.ana, date(2026, 3, 15))

        self.assertEqual(datos["servicios_diarios"][0]["etiqueta"], "09/03")
        self.assertEqual([d["valor"] for d in datos["servicios_diarios"]], [1, 0, 0, 0, 0, 0, 2])
        self.assertEqual([d["valor"] for d in datos["comisiones_diarias"]], [80, 0, 0, 0, 0, 0, 600])

    def test_el_inicio_muestra_los_graficos_solo_al_administrador(self):
        jefa = self.crear_empleado("jefa", "20111222", admin=True)
        self.client.force_login(jefa.usuario)
        url = reverse("inicio:home")
        self.assertContains(self.client.get(url), "Todavía no hay ingresos")
        self.realizar(self.ana, "Corte", "128400")
        self.assertContains(self.client.get(url), "$ 128.400</strong>")
        self.client.force_login(self.ana.usuario)
        self.assertNotContains(self.client.get(url), "Ingresos por mes")


class AdministradoresFueraDeLaOperacionTests(PruebaBase):
    def setUp(self):
        self.jefa = self.crear_empleado("jefa", "20111222", admin=True)
        self.ana = self.crear_empleado("ana", "30111222")
        self.client.force_login(self.jefa.usuario)

    def test_no_se_les_registra_asistencia_ni_servicios(self):
        url = reverse("asistencias:marcar")
        self.client.post(url, {"empleado": self.jefa.pk, "accion": "ingreso"})
        self.assertFalse(self.jefa.asistencias.exists())

        panel = self.client.get(reverse("asistencias:lista"))
        self.assertEqual([e["empleado"] for e in panel.context["empleados"]], [self.ana])

        # Aunque tuviera una asistencia abierta de antes, no se puede elegir.
        RegistroAsistencia.objects.create(empleado=self.jefa, fecha_hora_ingreso=timezone.now())
        formulario = self.client.get(reverse("operaciones:realizado_crear")).context["form"]
        self.assertNotIn(self.jefa, formulario.fields["empleado"].queryset)

    def test_no_aparecen_en_los_filtros_ni_en_liquidaciones(self):
        for nombre in ("asistencias:lista", "operaciones:realizados"):
            filtros = self.client.get(reverse(nombre)).context["filtros_ui"]
            opciones = next(f for f in filtros if f["param"] == "empleado")["opciones"]
            self.assertEqual([o["etiqueta"] for o in opciones], ["ana Prueba"])

        url = reverse("liquidaciones:lista")
        self.assertEqual(list(self.client.get(url).context["empleados"]), [self.ana])
        self.assertEqual(self.client.get(url, {"empleado": self.jefa.pk}).status_code, 404)
        registro = RegistroMensual.actualizar(self.jefa.pk, 2026, 3)
        detalle = reverse("liquidaciones:servicios", args=[registro.pk])
        self.assertEqual(self.client.get(detalle).status_code, 404)


class PermisosTests(PruebaBase):
    def setUp(self):
        self.admin = self.crear_empleado("jefa", "20111222", admin=True)
        self.ana = self.crear_empleado("ana", "30111222")

    def comprobar(self, nombres, estado):
        for nombre in nombres:
            with self.subTest(pantalla=nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, estado)

    def test_sin_sesion_se_pide_ingresar(self):
        self.comprobar(PANTALLAS_DE_ADMINISTRADOR + PANTALLAS_DE_EMPLEADO, 302)

    def test_administrador(self):
        self.client.force_login(self.admin.usuario)
        self.comprobar(PANTALLAS_DE_ADMINISTRADOR, 200)
        self.comprobar(PANTALLAS_DE_EMPLEADO, 403)

    def test_empleado(self):
        self.client.force_login(self.ana.usuario)
        self.comprobar(PANTALLAS_DE_EMPLEADO, 200)
        self.comprobar(PANTALLAS_DE_ADMINISTRADOR, 403)
        for nombre in PANTALLAS_DE_EMPLEADO:
            self.assertEqual(self.client.post(reverse(nombre)).status_code, 405)

    def test_cuenta_sin_ficha_de_empleado(self):
        usuario = Usuario.objects.create_user(
            "sola", "sola@example.test", CLAVE, is_active=True, estado=Usuario.Estado.APROBADO
        )
        self.client.force_login(usuario)
        self.comprobar(PANTALLAS_DE_EMPLEADO, 403)
        self.assertContains(self.client.get(reverse("inicio:home")), "no tiene una ficha")


class InicioTests(PruebaBase):
    def setUp(self):
        self.ana = self.crear_empleado("ana", "30111222")
        self.bea = self.crear_empleado("bea", "31111222")
        self.propio = self.realizar(self.ana, "PROPIO", "1000", observacion="NOTA")
        self.realizar(self.ana, "ANULADO", "500", activo=False)
        self.ajeno = self.realizar(self.bea, "AJENO", "700")

    def test_el_empleado_ve_solo_lo_suyo(self):
        self.client.force_login(self.ana.usuario)
        respuesta = self.client.get(reverse("inicio:home"))
        self.assertNotContains(respuesta, "servicios recientes")
        self.assertContains(respuesta, "Liquidación de")
        liquidacion = respuesta.context["liquidacion"]
        self.assertEqual(liquidacion.empleado, self.ana)
        self.assertEqual(str(liquidacion.total_generado), "1000.00")
        self.assertEqual(str(liquidacion.total_comisiones), "400.00")
        self.assertEqual(respuesta.context["servicios_del_mes"], 1)
        self.assertContains(
            respuesta, reverse("liquidaciones:mis_servicios_del_mes", args=[liquidacion.pk])
        )
        self.assertEqual(respuesta.context["servicios_hoy"], 1)
        self.assertEqual(str(respuesta.context["comision_hoy"]), "400.00")

    def test_el_administrador_cuenta_solo_registros_habilitados(self):
        self.client.force_login(self.crear_empleado("jefa", "20111222", admin=True).usuario)
        respuesta = self.client.get(reverse("inicio:home"))
        self.assertEqual(respuesta.context["servicios_realizados_hoy"], 2)

    def test_detalle_del_mes_propio_filtrado_y_sin_observaciones(self):
        propio = RegistroMensual.objects.get(empleado=self.ana)
        ajeno = RegistroMensual.objects.get(empleado=self.bea)
        self.client.force_login(self.ana.usuario)
        url = reverse("liquidaciones:mis_servicios_del_mes", args=[propio.pk])
        respuesta = self.client.get(url, {"servicio": self.ajeno.servicio_id})
        self.assertContains(respuesta, "PROPIO")
        self.assertNotContains(respuesta, "AJENO")
        self.assertContains(respuesta, "ANULADO")
        self.assertContains(respuesta, 'estado-inactivo">Inhabilitado</span>')
        self.assertNotContains(respuesta, "NOTA")
        otro = reverse("liquidaciones:mis_servicios_del_mes", args=[ajeno.pk])
        self.assertEqual(self.client.get(otro).status_code, 404)

    def test_los_inhabilitados_se_ven_pero_no_suman(self):
        self.client.force_login(self.ana.usuario)
        respuesta = self.client.get(reverse("liquidaciones:mis_liquidaciones"))
        registro = respuesta.context["registros"][0]
        self.assertContains(respuesta, "ANULADO")
        self.assertEqual(len(registro.ultimos), 2)
        self.assertEqual(registro.cantidad, 1)
        self.assertEqual(str(registro.total_generado), "1000.00")

        jefa = self.crear_empleado("jefa", "20111222", admin=True)
        self.client.force_login(jefa.usuario)
        url = reverse("liquidaciones:servicios", args=[registro.pk])
        self.assertNotContains(self.client.get(url), "ANULADO")

    def test_el_detalle_del_mes_muestra_la_comision_de_cada_servicio(self):
        registro = RegistroMensual.objects.get(empleado=self.ana)
        jefa = self.crear_empleado("jefa", "20111222", admin=True)
        for usuario, nombre in (
            (self.ana.usuario, "liquidaciones:mis_servicios_del_mes"),
            (jefa.usuario, "liquidaciones:servicios"),
        ):
            self.client.force_login(usuario)
            respuesta = self.client.get(reverse(nombre, args=[registro.pk]))
            self.assertContains(respuesta, "Comisión (40%)</th>")
            self.assertContains(respuesta, "<td>$ 400,00</td>")

    def test_los_estados_se_muestran_como_etiquetas(self):
        self.client.force_login(self.crear_empleado("jefa", "20111222", admin=True).usuario)
        respuesta = self.client.get(reverse("operaciones:realizados"))
        self.assertContains(respuesta, 'estado-activo">Activo</span>')
        self.assertContains(respuesta, 'estado-inactivo">Inhabilitado</span>')

    def test_la_lista_de_servicios_tiene_una_columna_por_dato(self):
        self.client.force_login(self.crear_empleado("jefa", "20111222", admin=True).usuario)
        for nombre in ("operaciones:servicios", "operaciones:realizados"):
            respuesta = self.client.get(reverse(nombre))
            for fila in respuesta.context["filas"]:
                self.assertEqual(len(fila["valores"]), len(respuesta.context["columnas"]))
