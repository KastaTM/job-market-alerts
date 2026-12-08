# Job Market Alerts (POC)

Consulta cada día los portales de empleo corporativos de 58 empresas activas (lista en `config/companies.yaml`): 37 en Workday (DWS va dentro de Deutsche Bank), 16 en SAP SuccessFactors, 2 en Teamtailor, 1 en Avature, SAP a través del sitemap de su web de empleo y BNP Paribas a través de su web. Filtra las ofertas por puesto y ubicación y avisa por Telegram de las nuevas. Guarda el estado en SQLite.

> **Dónde se ejecuta:** cada día a las 19:30 (configurable) en un ordenador con Windows (Programador de tareas). Workday responde `HTTP 429` a las peticiones que llegan desde GitHub Actions (ver `docs/VALIDATION_REPORT.md`, sección 6), así que el cron de GitHub está desactivado. El workflow se conserva para ejecuciones manuales o para un runner propio.

```
Workday CXS API / SuccessFactors HTML ──► listado (paginado) ──► filtro de título ──► detalle solo de candidatas
      ──► filtro de ubicación ──► SQLite (deduplicación + histórico) ──► Telegram
```

## Estructura

```
config/companies.yaml   empresas: proveedor y datos del portal (Workday: host, tenant, site, facetas; SuccessFactors: base_url)
config/filters.yaml     puestos, ubicaciones (con alias), exclusiones y overrides por empresa
src/providers/workday.py         adaptador para cualquier portal Workday (API JSON pública)
src/providers/successfactors.py  adaptador para portales SuccessFactors con resultados en HTML
src/providers/teamtailor.py      adaptador Teamtailor (feed RSS público)
src/providers/avature.py         adaptador Avature (páginas de búsqueda)
src/providers/sitemap_jsonld.py  sitemap de ofertas + JSON-LD JobPosting (SAP)
src/providers/bnpparibas.py      web de empleo de BNP Paribas (HTML, filtrada por áreas)
src/providers/http.py            timeouts, reintentos y robots.txt (con comodines) comunes
src/filters.py          filtros sin distinguir mayúsculas ni acentos, por palabra completa
src/database.py         SQLite: identidad (empresa, requisición), estados de notificación
src/notifier.py         Telegram Bot API
src/pipeline.py         orquestación y modos de ejecución
src/schedule.py         puerta horaria de 21:30 Europe/Madrid (horario de verano/invierno)
scripts/*_state.sh      restaura/guarda data/jobs.db en la rama job-state
docs/                   descubrimiento P0, informe de validación y backlog
```

## Instalación local

Requiere Python 3.12+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
```

## Ejecución

```bash
# 1. Comprobar sin escribir nada ni enviar mensajes
python main.py --mode dry-run

# 2. Inicializar el histórico (guarda las ofertas actuales como "baseline", sin avisos)
python main.py --mode bootstrap

# 3. Ejecución normal: detecta nuevas, guarda y notifica
#    Copia .env.example a .env y rellena TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID
#    (main.py lee .env automáticamente; las variables de entorno reales tienen prioridad)
python main.py --mode monitor

# Enviar un mensaje real de prueba a Telegram (no modifica el estado)
python main.py --test-notification

# Opciones útiles
python main.py --mode dry-run --companies airbus,bbva -v
python main.py --mode monitor --max-notifications 10
```

| Modo | Lee portales | Escribe SQLite | Envía Telegram |
|---|---|---|---|
| `dry-run` | sí | no (abre la BD en solo lectura) | no |
| `bootstrap` | sí | sí, ofertas nuevas como `baseline` | no |
| `monitor` | sí | sí, ofertas nuevas como `pending` | sí |

Salvaguardas:
- En `monitor`, si una empresa no se ha inicializado nunca (primera ejecución o empresa recién añadida), sus ofertas se guardan como `baseline` en lugar de notificarse.
- Como mucho 25 avisos por ejecución (`--max-notifications`); el resto se envía en la siguiente.
- Si un envío falla, la oferta sigue `pending` y se reintenta en la siguiente ejecución, hasta 5 intentos (después pasa a `failed`).
- Si falla una empresa, las demás siguen. El código de salida es 1 para que el fallo se vea en Actions.

El código de salida es 0 si todo fue bien y 1 si hubo errores de extracción o de envío.

## Ejecución diaria en Windows

Una sola vez, desde la carpeta del proyecto:

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py --mode bootstrap
copy .env.example .env
python main.py --test-notification
powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1
```

Antes de `--test-notification`, rellena en `.env` las dos variables de Telegram (ver la sección siguiente).

La tarea `JobMarketAlerts` ejecuta `scripts\run_monitor.cmd` todos los días a las 19:30 (otra hora: `register_task.ps1 -At "21:30"`), en la hora local de Windows, así que el cambio de horario de verano e invierno no requiere nada. **El ordenador tiene que estar encendido y con tu sesión de Windows iniciada.** La tarea se lanza en tu propio PC; no hay nada ejecutándose en la nube.
- Si a la hora programada el PC está apagado o suspendido, la ejecución se hace en cuanto vuelva a estar disponible (`StartWhenAvailable`). No se pierde el día, solo se retrasa.
- Si el PC pasa uno o varios días apagado, al encenderlo se hace una sola ejecución que compara todas las ofertas publicadas con las ya guardadas, así que avisa de todo lo nuevo de esos días. Excepción: una oferta publicada y retirada mientras el PC estaba apagado no se detecta. Como mucho se envían 25 avisos por ejecución; el resto llega en la siguiente.
- Con `register_task.ps1 -WakeToRun`, Windows despierta el PC de la suspensión a la hora programada. Un PC apagado no se puede despertar.
- Necesita red: si no hay conexión, espera a que la haya.

- **Logs:** `logs\monitor.log` (ignorado por git).
- **Estado:** `data\jobs.db`.
- **Lanzarla a mano:** `schtasks /run /tn JobMarketAlerts`.
- **Quitarla:** `Unregister-ScheduledTask -TaskName JobMarketAlerts` (PowerShell).

## Telegram

1. Crea un bot con [@BotFather](https://t.me/BotFather) (`/newbot`) y copia el token.
2. Escribe cualquier mensaje al bot desde tu cuenta.
3. Abre `https://api.telegram.org/bot<TOKEN>/getUpdates` y copia `message.chat.id`.
4. En local: `.env` (ignorado por git). En GitHub: *Settings → Secrets and variables → Actions → New repository secret*, con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`.

El token no se escribe en logs ni en mensajes de error: se redacta.

## GitHub Actions (cron desactivado)

Workflow: `.github/workflows/monitor.yml`. **Hoy Workday bloquea los runners de GitHub con `HTTP 429`**, así que la programación está comentada. Lo siguiente aplica si se reactiva, por ejemplo con un runner self-hosted.

- **Programación:** dos crons, `30 19 * * *` y `30 20 * * *` (UTC). `src/schedule.py` deja pasar solo el que corresponde a las 21:30 en Madrid según la fecha, así que se adapta solo al horario de verano e invierno. La decisión depende del cron programado y no de la hora real de arranque, así que un retraso del scheduler de GitHub (frecuente, a veces de decenas de minutos) no hace que se salte el día.
- **Manual:** *Actions → Job monitor → Run workflow*, eligiendo `dry-run`, `monitor` o `bootstrap` y, si quieres, las empresas.
- **Logs:** en cada ejecución de *Actions*, paso "Run pipeline".
- **Estado:** `data/jobs.db` se restaura desde la rama `job-state` al empezar y se guarda al terminar (también si el pipeline falla, para no repetir avisos ya enviados). `main` nunca recibe commits de datos. `concurrency` impide dos ejecuciones simultáneas.
- **Permisos:** `contents: write` para poder hacer push a `job-state`.

Puesta en marcha:
1. Sube el repositorio a GitHub (rama `main`).
2. Crea los dos secrets.
3. Lanza manualmente `dry-run` y revisa el log.
4. Lanza manualmente `bootstrap`, que crea la rama `job-state`.
5. A partir de ahí, la ejecución diaria funciona sola.

Para ver el estado: `git fetch origin job-state && git show origin/job-state:jobs.db > /tmp/jobs.db && sqlite3 /tmp/jobs.db "select company, title, notification_status, first_seen_at from jobs order by first_seen_at desc limit 20"`.

## Añadir una empresa con Workday

1. Abre su buscador de empleo. La URL tiene la forma `https://{host}/{idioma}/{site}` y el tenant es la primera etiqueta del host.
2. Comprueba el contrato: `POST https://{host}/wday/cxs/{tenant}/{site}/jobs` con `{"appliedFacets":{},"limit":20,"offset":0,"searchText":""}`.
3. Si `total` es 2000 o más, configura `facet_filter`. Busca en `facets` cómo se llama la faceta de país en ese tenant.
4. Añade el bloque a `config/companies.yaml`. La primera ejecución de esa empresa se guarda como `baseline` y no genera avisos.

## Añadir una empresa con SAP SuccessFactors

Sirve para portales cuya búsqueda devuelve los resultados en el HTML. Suelen tener URLs de oferta con la forma `/job/<texto>/<número>/`.

1. Abre `https://<portal>/search/?q=&startrow=0`. Debe mostrar ofertas y un contador ("Results 1 – 25 of 600" o "Showing 1 to 7 of 7 Jobs").
2. Comprueba que `robots.txt` no bloquea `/search/` ni `/job/`.
3. Si la página de búsqueda no trae ofertas en el HTML porque las pinta el navegador (Moeve, BMW, BASF, SEAT), el adaptador no sirve. Esos portales sacan los datos de `/services/`, que su `robots.txt` prohíbe.
4. Añade un bloque con `provider: successfactors` y `base_url`. Prueba primero con `python main.py --mode dry-run --companies <clave>` y después ejecuta `bootstrap` con esa clave.

## Añadir una empresa con Teamtailor, Avature o sitemap con JSON-LD

- **Teamtailor:** `provider: teamtailor` y `base_url` (por ejemplo `https://careers.vueling.com`). Comprueba antes que `{base_url}/jobs.rss` responde.
- **Avature:** `provider: avature` y `base_url` hasta el nombre del portal (por ejemplo `https://mercadona.avature.net/es_ES/Careers`). Comprueba antes que `{base_url}/SearchJobs/` lista ofertas. Ojo con los portales enormes: salen 6 ofertas por página.
- **Sitemap con JSON-LD:** `provider: sitemap_jsonld` y `sitemap_url`. Las URLs de oferta deben tener la forma `/jobs/<id>/<texto>/`; si es otra, añade `job_pattern` con los grupos `id` y `slug`. Cada oferta debe llevar un `JobPosting` en JSON-LD.

Todos los adaptadores leen `robots.txt`, comodines `*` y `$` incluidos, y no piden nada que prohíba. Otros ATS necesitarán un proveedor que implemente `JobProvider` (`list_postings` y `enrich`) y una rama en `build_provider`. Ver `docs/ATS_ANALYSIS.md`.

## Base de datos

Tabla `jobs`. La clave primaria es `(company_key, job_id)`, donde `job_id` es la requisición de Workday (`jobReqId`) o el número de la URL de la oferta en SuccessFactors. Guarda título, ubicaciones (JSON), país, fecha de publicación, URL, `first_seen_at`, `last_seen_at`, `notification_status` (`baseline` | `pending` | `sent` | `failed`), número de intentos, último error y `notified_at`. Las ofertas que desaparecen del portal se quedan en la tabla como histórico.

La tabla `bootstrapped_companies` registra qué empresas ya tienen la línea base.
