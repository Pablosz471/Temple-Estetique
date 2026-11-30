# Temple Estetique

Sistema web de gestión para un salón de estética: empleados, asistencias, servicios, liquidaciones, historial de cambios y copias de seguridad.

## Funcionalidades

| Módulo | Qué permite |
|---|---|
| **Inicio** | Resumen del día, accesos rápidos y gráficos. Cada empleado ve solo su propia actividad |
| **Empleados** | Alta, edición, habilitación e inhabilitación, y restablecimiento de contraseñas |
| **Servicios** | Catálogo de servicios con su precio |
| **Servicios realizados** | Registro de los trabajos de cada empleado, con totales según los filtros aplicados |
| **Asistencias** | Ingreso, salida, reapertura y cierre automático al terminar el día |
| **Liquidaciones** | Total generado y comisión mensual por empleado |
| **Historial** | Registro de solo lectura de altas, cambios, ingresos y backups |
| **Backups** | Copias automáticas de la base de datos y descarga desde la interfaz |

## Roles y permisos

| Acción | Superusuario | Administrador | Empleado |
|---|:---:|:---:|:---:|
| Panel de Django (`/admin`) | Sí | No | No |
| Gestión del salón, historial y backups | Sí | Sí | No |
| Crear y editar empleados | Sí | Sí | No |
| Crear y editar administradores | Sí | No | No |
| Consultar sus asistencias y liquidaciones | No | No | Sí |

- El **superusuario** se crea por terminal con `createsuperuser`.
- Los **administradores** y **empleados** se crean desde la pantalla *Empleados*.
- A los administradores y superusuarios no se les registran asistencias, servicios ni liquidaciones.
- No existe registro público de cuentas.

## Reglas del negocio

- Cada empleado puede tener **una asistencia habilitada por día**. La jornada abierta se cierra al terminar el día (se muestra como 23:59).
- Solo se registra un **servicio realizado** si el empleado tiene una asistencia en curso. El monto es el precio vigente del servicio.
- De un servicio realizado solo se puede editar la **observación**. Para editarlo, habilitarlo o inhabilitarlo, la asistencia de ese día debe estar en curso; si es de hoy, se puede reabrir.
- La **comisión** es del 40 % de lo generado.
- No puede haber dos **servicios habilitados** con el mismo nombre.
- Los registros no se eliminan desde la aplicación: se **inhabilitan** y dejan de sumar en los totales.
- Cinco intentos de ingreso fallidos **bloquean la cuenta 15 minutos**.

## Tecnologías

- Python 3.12 y Django 5.2
- PostgreSQL 17
- Docker y Docker Compose
- Gunicorn, WhiteNoise y Caddy (HTTPS) en el servidor
- django-axes para el bloqueo de accesos
- HTML, CSS y JavaScript propios, sin frameworks de interfaz

## Instalación en desarrollo

Requisitos: **Docker Desktop** (en Windows, con WSL 2), Git y conexión a internet para construir las imágenes. No hace falta instalar Python ni PostgreSQL.

Los comandos son para PowerShell, en la carpeta del proyecto.

**1. Generar la configuración.** Crea el archivo `.env` con claves propias, sin sobrescribir uno existente:

```powershell
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/workspace" -w /workspace python:3.12-slim-bookworm python scripts/configurar.py
```

**2. Iniciar el sistema.** Las migraciones se aplican solas:

```powershell
docker compose up -d --build
```

**3. Crear el superusuario:**

```powershell
docker compose exec web python manage.py createsuperuser
```

**4. Abrir** <http://localhost:8000>.

Opcionalmente se pueden cargar tres servicios de ejemplo (con precio en cero):

```powershell
docker compose exec web python manage.py cargar_demo --usuario nombre-del-superusuario
```

### Uso diario

| Acción | Comando |
|---|---|
| Iniciar | `docker compose up -d` |
| Detener sin borrar datos | `docker compose stop` |
| Ver los registros de la aplicación | `docker compose logs -f web` |
| Aplicar cambios de `.env` | `docker compose up -d` |
| Reconstruir tras cambiar dependencias o el `Dockerfile` | `docker compose up -d --build` |
| Ejecutar las pruebas | `docker compose exec web python manage.py test` |

> **Cuidado:** `docker compose down -v` borra la base de datos. En desarrollo no elimina los archivos de la carpeta `backups/`.

## Configuración

Se define en `.env`, a partir de [.env.example](.env.example). Ese archivo contiene claves y **no debe subirse a Git**.

| Variable | Uso |
|---|---|
| `SITE_NAME` | Nombre que se muestra en el sistema |
| `APP_PORT` | Puerto local en desarrollo (8000) |
| `DJANGO_SECRET_KEY` | Clave de Django, generada automáticamente |
| `DJANGO_DEBUG` | `True` solo en desarrollo |
| `DJANGO_ALLOWED_HOSTS` | Direcciones desde las que se acepta el acceso |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Datos de la base |
| `APP_DOMAIN` | Dominio o nombre interno, solo en el servidor |

## Copias de seguridad

El servicio `backup` crea una copia cuando la última tiene 24 horas o más. Desde la pantalla **Backups** se puede generar una en el momento y descargar la última.

- Se conserva la última copia de cada uno de los 7 días más recientes y una por semana de las 4 semanas anteriores.
- En desarrollo se guardan en `backups/`; en el servidor, en el volumen `copias_seguridad`.
- Las copias quedan en el mismo equipo y sin cifrar: conviene descargar una cada semana y guardarla en un lugar seguro.

### Restaurar una copia

Se restaura en una base nueva, sin sobrescribir la actual. Copiar antes el archivo a `backups/` y reemplazar `ARCHIVO` por su nombre.

```powershell
docker compose stop web backup
docker compose cp backups/ARCHIVO.dump db:/tmp/restaurar.dump
docker compose exec db createdb -U pp2 pp2_restaurada
docker compose exec db pg_restore -U pp2 --exit-on-error --single-transaction --no-owner --no-privileges -d pp2_restaurada /tmp/restaurar.dump
```

Después, cambiar `POSTGRES_DB=pp2_restaurada` en `.env` y ejecutar `docker compose up -d`.

## Contraseñas

No hay recuperación por correo.

- Cada usuario puede cambiar la suya desde **Cambiar contraseña**.
- El administrador restablece la de un empleado desde **Empleados → Editar → Restablecer contraseña**.
- El superusuario puede restablecer la de cualquier cuenta.

Si el superusuario olvida la suya:

```powershell
docker compose exec web python manage.py changepassword nombre-de-usuario
```

Para desbloquear una cuenta tras varios intentos fallidos:

```powershell
docker compose exec web python manage.py axes_reset_username nombre-de-usuario
```

## Instalación en un servidor

Se usa [compose.servidor.yaml](compose.servidor.yaml), que no debe combinarse con `compose.yaml`. Incluye HTTPS, `DEBUG` desactivado y reinicio automático.

1. Generar `.env`, agregar `APP_DOMAIN` (sin `https://`) y establecer `DJANGO_DEBUG=False`.
2. Para una red local, copiar `infra/Caddyfile.local` sobre `infra/Caddyfile`.
3. Construir, preparar la base e iniciar:

```bash
docker compose -f compose.servidor.yaml build
docker compose -f compose.servidor.yaml up -d db
docker compose -f compose.servidor.yaml run --rm web python manage.py migrate --noinput
docker compose -f compose.servidor.yaml run --rm web python manage.py createsuperuser
docker compose -f compose.servidor.yaml up -d
```

En cada actualización: generar un backup, reconstruir las imágenes y ejecutar `migrate`.

Los requisitos del equipo, el dominio y los certificados se detallan en [docs/05_SERVIDOR.txt](docs/05_SERVIDOR.txt).

## Estructura del proyecto

```text
apps/                 Módulos del salón
  asistencias_app/
  auditoria_app/      Historial de cambios
  empleados_app/
  liquidaciones_app/
  respaldos_app/      Copias de seguridad
  servicios_app/
config/               Configuración de Django
cuentas/              Usuarios e inicio de sesión
inicio/               Pantallas de inicio y gráficos
templates/            Plantillas HTML
static/css/           Estilos: componentes y páginas
infra/                Configuración de Caddy
scripts/              Configuración inicial y entrega
docs/                 Guías de instalación y entrega
```

La zona horaria del sistema es `America/Argentina/Salta`.
