"""Datos de los gráficos de las pantallas de inicio. Solo cuenta registros habilitados."""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone

from apps.asistencias_app.models import RegistroAsistencia
from apps.liquidaciones_app.models import MESES
from apps.servicios_app.models import ServicioRealizado

MESES_DE_INGRESOS = 6
DIAS_DE_SERVICIOS = 30
SERVICIOS_EN_EL_RANKING = 5
DIAS_DEL_EMPLEADO = 7


def _porcentajes(filas):
    """Agrega a cada fila el largo de su barra, relativo al valor más alto."""
    maximo = max((fila["valor"] for fila in filas), default=0)
    for fila in filas:
        fila["porcentaje"] = round(fila["valor"] * 100 / maximo) if maximo else 0
    return filas


def _habilitados():
    # order_by() quita el orden del modelo, que impediría agrupar.
    return ServicioRealizado.objects.filter(activo=True).order_by()


def ingresos_por_mes(hoy):
    """Total generado en cada uno de los últimos meses, incluido el actual."""
    actual = hoy.year * 12 + hoy.month - 1
    meses = [divmod(actual - atras, 12) for atras in reversed(range(MESES_DE_INGRESOS))]
    anio, mes = meses[0]
    consulta = (
        _habilitados()
        .filter(fecha_hora__date__gte=date(anio, mes + 1, 1), fecha_hora__date__lte=hoy)
        .values(periodo=TruncMonth("fecha_hora"))
        .annotate(total=Sum("monto_servicio"))
    )
    totales = {}
    for fila in consulta:
        periodo = timezone.localtime(fila["periodo"])
        totales[(periodo.year, periodo.month - 1)] = fila["total"]
    return _porcentajes([
        {
            "etiqueta": MESES[mes][:3],
            "periodo": f"{MESES[mes]} {anio}",
            "valor": totales.get((anio, mes), Decimal("0")),
        }
        for anio, mes in meses
    ])


def servicios_mas_realizados(hoy):
    """Servicios habilitados con más realizaciones en los últimos 30 días."""
    consulta = (
        _habilitados()
        .filter(
            servicio__activo=True,
            fecha_hora__date__gte=hoy - timedelta(days=DIAS_DE_SERVICIOS - 1),
            fecha_hora__date__lte=hoy,
        )
        .values("servicio", "servicio__nombre_servicio")
        .annotate(valor=Count("pk"))
        .order_by("-valor", "servicio__nombre_servicio")[:SERVICIOS_EN_EL_RANKING]
    )
    return _porcentajes(
        [{"etiqueta": f["servicio__nombre_servicio"], "valor": f["valor"]} for f in consulta]
    )


def servicios_por_empleado(hoy):
    """Cantidad de servicios de cada empleado habilitado en el mes en curso."""
    consulta = (
        _habilitados()
        .filter(
            empleado__activo=True,
            fecha_hora__date__gte=hoy.replace(day=1),
            fecha_hora__date__lte=hoy,
        )
        .values("empleado", "empleado__nombre", "empleado__apellido")
        .annotate(valor=Count("pk"))
        .order_by("-valor", "empleado__apellido", "empleado__nombre")
    )
    return _porcentajes([
        {"etiqueta": f"{f['empleado__nombre']} {f['empleado__apellido']}", "valor": f["valor"]}
        for f in consulta
    ])


def graficos_de_empleado(empleado, hoy):
    """Comisión y cantidad de servicios del empleado en cada uno de los últimos días."""
    dias = [hoy - timedelta(days=atras) for atras in reversed(range(DIAS_DEL_EMPLEADO))]
    consulta = (
        _habilitados()
        .filter(empleado=empleado, fecha_hora__date__gte=dias[0], fecha_hora__date__lte=hoy)
        .values(dia=TruncDate("fecha_hora"))
        .annotate(total=Sum("monto_servicio"), cantidad=Count("pk"))
    )
    por_dia = {fila["dia"]: fila for fila in consulta}

    def serie(valor_de):
        return _porcentajes([
            {
                "etiqueta": dia.strftime("%d/%m"),
                "periodo": dia.strftime("%d/%m/%Y"),
                "valor": valor_de(por_dia.get(dia, {})),
            }
            for dia in dias
        ])

    return {
        "comisiones_diarias": serie(lambda f: RegistroAsistencia.comision_de(f.get("total"))),
        "servicios_diarios": serie(lambda f: f.get("cantidad", 0)),
        "hay_actividad": bool(por_dia),
    }


def graficos(hoy):
    ingresos = ingresos_por_mes(hoy)
    return {
        "ingresos_por_mes": ingresos,
        "hay_ingresos": any(fila["valor"] for fila in ingresos),
        "servicios_mas_realizados": servicios_mas_realizados(hoy),
        "servicios_por_empleado": servicios_por_empleado(hoy),
        "mes_actual": MESES[hoy.month - 1].lower(),
    }
