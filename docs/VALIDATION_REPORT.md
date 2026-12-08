# Informe de validación de la POC

Fecha: 2026-12-07. Se distingue entre **implementado** (el código existe), **verificado** (se ha comprobado y se indica cómo) y **pendiente** (falta comprobarlo, con el motivo).

## 1. Resumen

| Fase | Estado |
|---|---|
| P0 Source Discovery | Verificado en directo (navegador) para las 5 empresas |
| P1 Extracción y normalización | Implementado. Verificado con tests sobre respuestas reales capturadas y con una réplica en navegador contra los portales en directo |
| P2 Filtros, SQLite, deduplicación, bootstrap | Implementado y verificado con tests |
| P3 Telegram | Implementado, verificado con dobles de prueba y **con un envío real** (sección 7) |
| P4 GitHub Actions | Implementado. Scripts de estado verificados contra un remoto git local. **Ejecución real pendiente** de publicar el repositorio |
| P5 Validación | 88 tests en verde. Este informe y el backlog |

## 2. Qué se ha verificado y cómo

### 2.1 Contratos de los portales (en directo, 2026-12-07)
Desde el navegador integrado, con peticiones sin cookies (`credentials: 'omit'`) a la API CXS de cada tenant. Los detalles están en `docs/P0_source_discovery.md`.

### 2.2 Cadena completa de extracción y filtrado contra los portales reales
El entorno de desarrollo no tiene salida a Internet, así que la lógica del adaptador y de los filtros se ejecutó como réplica en JavaScript dentro del navegador:
- mismas expresiones regulares que genera `src/filters.py`, exportadas desde Python;
- misma resolución de facetas;
- misma paginación hasta `min(total, 2000)`;
- mismo detalle solo para las ofertas cuyo título encaja.

Resultado:

| Empresa | Listadas | Duplicados en la paginación | Peticiones | Título encaja | **Relevantes** |
|---|---|---|---|---|---|
| Airbus (8 países) | 1065 | 0 | 69 | 14 | **7** |
| BBVA (8 países) | 34 | 0 | 4 | 1 | **1** |
| Repsol (8 países) | 26 | 0 | 3 | 0 | 0 |
| Roche (sin faceta) | 1198 | 0 | 79 | 19 | **6** |
| bp (8 países) | 35 | 0 | 3 | 0 | 0 |

Ofertas relevantes de ese día, que serían la línea base del `bootstrap`:
- Airbus: JR10460903 Data Scientist AI (Lisboa/Coimbra) · JR10457021 Data Governance Specialist (Lisboa) · JR10446958 Procurement Data Analyst (Lisboa) · JR10403876 Data Engineer - Airline Operations Intelligence (Lisboa) · JR10451411 PMO for Aerostructures Data Governance (Lisboa) · JR10448810 A400M Fleet maintenance data analyst (Getafe) · JR10446290 Data Scientist (Lisboa).
- BBVA: JR00119926 Talent & Culture - Data Scientist - Senior Manager / Senior Expert (Madrid).
- Roche: 202603-107719 Senior Data Architect (Madrid) · 202607-119118 Lead AI Engineer (Madrid) · 202610-125078 Data Scientist / Engineer - DELT (Basilea) · 202606-116393 D2P Senior Data Scientist (Madrid) · 202610-126099 Senior AI Engineer - Imaging (Basilea) · 202607-119177 Data Governance & Data Management Specialist (Madrid).

Con esto se cumple el criterio de "al menos dos empresas", con un mismo adaptador para todas, **a nivel de contrato y lógica**. Falta la confirmación con el propio código Python (ver 3.1).

### 2.3 Tests automatizados (`python -m pytest -q`: 88 passed)
Sin red. Usan respuestas reales capturadas en P0 (`tests/fixtures/`).

| Área | Qué cubren |
|---|---|
| `test_workday.py` | paginación con `total` solo en la primera página; corte en 2000 aunque la API siga devolviendo páginas; facetas anidadas (Airbus) y de nivel superior (Repsol); faceta inexistente → error de contrato; detalle de los 5 tenants (requisición con guion en Roche, sufijo `-1` en bp); reintentos ante 503 y no ante 400 |
| `test_filters.py` | mayúsculas y acentos; palabra completa ("Intern" no excluye "International"); las 8 exclusiones; alias de ubicación con los formatos reales de cada portal; overrides por empresa |
| `test_database.py` | identidad `(empresa, requisición)`; `first_seen_at` estable; la línea base nunca se notifica; un fallo deja la oferta `pending` hasta 5 intentos; histórico al reabrir; modo de solo lectura que no escribe ni crea el fichero |
| `test_notifier.py` | formato del mensaje del brief; escape HTML; reintento ante 429; el token nunca aparece en los errores |
| `test_pipeline.py` | el bootstrap no notifica; una oferta nueva se notifica una sola vez aunque se ejecute varias veces; reintento tras un fallo de envío; sin credenciales los avisos siguen pendientes; tope de avisos por ejecución; el dry-run no cambia nada; el fallo de una empresa no afecta a las demás; una empresa nueva no inunda de avisos; solo se pide el detalle de candidatas no conocidas |
| `test_schedule.py` | 21:30 en Madrid en invierno y en verano, los días de cambio de hora y con un retraso de más de 2 h del scheduler |

Comprobación de que los tests detectan errores: al quitar los límites de palabra de `src/filters.py`, `test_exclusion_is_whole_word` falla como se esperaba.

### 2.4 Persistencia en la rama `job-state`
`scripts/restore_state.sh` y `scripts/save_state.sh` se ejecutaron contra un repositorio git local que hacía de `origin`, con dos clones superficiales sucesivos como en Actions:
- sin la rama, el restore informa y no falla, y el save crea `job-state` como rama huérfana;
- el segundo clon restaura la BD con el contenido de la primera ejecución;
- el save añade un commit hijo; si no hay cambios, no crea commit;
- `main` no recibe ningún commit de datos.

### 2.5 Ejecución sin red
`python main.py --mode dry-run` en un entorno sin salida a Internet: cada empresa falla de forma aislada tras 3 intentos con espera, se muestra el resumen y no se crea ninguna base de datos.

## 3. Pendiente (y por qué)

| # | Pendiente | Motivo | Cómo cerrarlo |
|---|---|---|---|
| 3.1 | Primera ejecución real del código Python contra Workday | **Verificado en local** (sección 6). **Bloqueado en Actions.** En GitHub Actions (run `47806104699`, 2026-12-07 11:02 UTC) los 5 portales responden `HTTP 429` desde la primera petición. Los tests pasaron y el pipeline aisló el error por empresa como estaba previsto | Workday rechaza estas peticiones desde los runners de GitHub. No se intentará camuflar el cliente como navegador para esquivarlo (el brief pide respetar las restricciones de acceso). Opciones en la sección 6 |
| 3.2 | Notificación real por Telegram | Necesita token, chat id y tu autorización | Crear el bot, añadir los secrets y lanzar `monitor` tras borrar la marca `sent` de una oferta, o esperar a una oferta nueva |
| 3.3 | Ejecución programada | Cron de GitHub descartado por el 429 | Registrar la tarea de Windows y revisar `logs\monitor.log` tras la primera ejecución |
| 3.4 | Comportamiento en los días de cambio de hora en Actions | Solo probado de forma unitaria | Revisar los logs del 29/03/2027 |

## 4. Criterios de aceptación

| Criterio | Estado |
|---|---|
| Ofertas de al menos dos empresas | **Verificado con el código Python** en local: 5 empresas listadas, relevantes en Airbus, BBVA y Roche. Desde GitHub Actions: HTTP 429 |
| Mismo adaptador Workday | Verificado: un único `WorkdayProvider`, 5 empresas solo por YAML |
| Filtros correctos | Verificado (tests y datos reales) |
| Almacenamiento en SQLite | Verificado (tests) |
| Primera ejecución sin avisos masivos | Verificado (tests: bootstrap y auto-bootstrap por empresa) |
| Oferta nueva → aviso por Telegram | Lógica verificada. Envío real pendiente (3.2) |
| Sin duplicados en ejecuciones sucesivas | Verificado (tests) |
| Reintentos tras un fallo de envío | Verificado (tests) |
| Ejecución automática | En Actions la extracción recibe 429, así que se sustituye por el Programador de tareas de Windows (21:30 hora local). Pendiente de registrar la tarea y ver la primera ejecución |
| Estado entre ejecuciones | En local, `data/jobs.db` persiste en disco (verificado por tests al reabrir). Los scripts de la rama `job-state` están verificados pero sin uso mientras el cron de Actions siga desactivado |
| Sin credenciales expuestas | Verificado: `.env` ignorado, secrets por entorno, token redactado en errores (test), ningún secreto en el repositorio |
| Documentación reproducible | README, P0, este informe y backlog |

## 5. Decisiones técnicas
- **Requests** en vez de HTTPX: ya estaba disponible y no hace falta nada asíncrono.
- **Faceta de país en el servidor** en lugar de búsqueda por palabras clave: `searchText` de Workday es difuso (con "Machine Learning Engineer" devuelve "Payroll Administrator") y no garantiza exhaustividad. La faceta reduce el volumen (Airbus pasa de ≥2000 a 1065) y es necesaria para esquivar el tope de 2000.
- **Detalle solo para candidatas** (título que encaja y oferta no almacenada todavía): unas 70 peticiones diarias en Airbus en lugar de más de 1000.
- **Identidad = `jobReqId`**, no el `externalPath`, que cambia si se republica la oferta.
- **Doble cron con puerta horaria** en lugar de un cron UTC fijo, para respetar las 21:30 de Madrid todo el año y tolerar los retrasos del scheduler.
- **Rama `job-state` con historial**, sin force-push, para poder recuperar un estado anterior.

## 6. Bloqueo de Workday en GitHub Actions (2026-12-07)

Primera ejecución real (`dry-run`, disparada a mano): checkout, puerta horaria, dependencias, 88 tests y restauración del estado correctos. En el paso "Run pipeline", la primera petición a cada uno de los 5 tenants devolvió `HTTP 429`, y los 3 reintentos con espera también. Cada empresa falló de forma aislada y el job terminó con código 1, que es el comportamiento diseñado.

Un 429 desde la primera petición no se debe al volumen de esta POC: todo indica que Workday limita el tráfico automatizado que llega desde las IP de centro de datos de GitHub. No se ha intentado eludirlo (User-Agent de navegador, proxies o rotación de IP), porque sería saltarse una restricción de acceso del portal.

### Resultado de la opción 1 (2026-12-07 12:09–12:12, Windows, conexión doméstica, Python 3.12)

`python main.py --mode dry-run` con el código Python real: **sin errores** y con los mismos resultados que la réplica en navegador.

| Empresa | Listadas | Peticiones | Título encaja | Relevantes |
|---|---|---|---|---|
| Airbus | 1063 | 55 + 14 detalles | 14 | 7 |
| BBVA | 34 | 3 + 1 | 1 | 1 |
| Repsol | 27 | 3 | 0 | 0 |
| Roche | 1182 | 60 + 18 | 18 | 6 |
| bp | 34 | 3 | 0 | 0 |

Duración: unos 3 minutos. Queda confirmado que el 429 depende del origen de las peticiones (IP de GitHub) y no del cliente. **Decisión:** ejecución diaria con el Programador de tareas de Windows (`scripts/register_task.ps1`) y cron de GitHub desactivado.

Opciones que se valoraron:
1. **Ejecutar en local** (IP doméstica) con el Programador de tareas de Windows. Primero hay que comprobar con `python main.py --mode dry-run` si desde ahí responde; si también da 429, la restricción es general y esta vía queda descartada.
2. **Sitemaps que Workday publica para rastreadores.** Su `robots.txt` anuncia `https://{host}/{site}/siteMap.xml`, que sería una vía de acceso prevista por el portal. Requiere otro proveedor (lista de URLs del sitemap + datos estructurados de cada oferta) y comprobar antes que no recibe también 429 desde Actions.
3. **Alertas por email de cada portal** (Workday permite crear alertas de empleo con cuenta de candidato), procesadas después. Queda fuera del alcance actual.

## 7. Validación en local con 33 empresas (2026-12-07)

| Prueba | Resultado |
|---|---|
| `dry-run` con 32 entradas (33 empresas) | Sin errores, unos 13 min, 53 relevantes (antes de los alias de Barcelona) |
| `bootstrap` | Sin errores, **61 ofertas guardadas como `baseline`**, 0 avisos enviados. Con los alias de Barcelona entran 6 de Mango y 2 más de Roche |
| `--test-notification` | **Mensaje real recibido en Telegram** (criterio P3 cumplido) |

Con esto quedan verificados con el código Python real: extracción en las 33 empresas, filtros, SQLite, que la primera ejecución no genere avisos masivos y el envío real por Telegram.

| Tarea de Windows (`schtasks /run`, modo `monitor`) | **Verificada**: 33 empresas, `errors=0`, `sent=0`, ningún `ERROR` en `logs\monitor.log`. Las ofertas guardadas en el bootstrap se reconocieron sin repetir avisos ni pedir su detalle (p. ej. Mango `relevant=6 enriched=0`) |

Ejecución diaria registrada a las 19:30 (hora local), con recuperación si el PC estaba apagado o suspendido.

**Pendiente de observar:** el primer aviso real de una oferta nueva en una ejecución programada. La lógica está cubierta por tests y el envío real ya se probó con `--test-notification`.

## 8. SuccessFactors y Amadeus: dry-run real (2026-12-07 16:34–16:37, Windows, conexión doméstica)

`python main.py --mode dry-run --companies amadeus,alstom,esteve,schindler,boehringer,indra,adidas,mapfre,telefonica,tecnicasreunidas,exolum,atos`, ejecutado por el usuario después de `git pull` (138 tests en verde en su PC).

| Empresa | Listadas | Total del portal | Peticiones de listado | Título encaja | Relevantes |
|---|---|---|---|---|---|
| Amadeus (Workday, 3 de 8 países con ofertas) | 17 | 17 | 2 | 0 | 0 |
| Alstom | 1751 | 1751 | 72 | 11 | 0 |
| Esteve | 10 | 10 | 2 | 0 | 0 |
| Schindler | 915 | 915 | 38 | 1 | 1 |
| Boehringer Ingelheim | 641 | 641 | 27 | 7 | 1 |
| Indra | 607 | 607 | 26 | 11 | 7 |
| adidas | 922 | 922 | 20 | 1 | 0 |
| MAPFRE | 92 | 92 | 5 | 1 | 1 |
| Telefónica | 182 | 182 | 14 | 2 | 2 |
| Técnicas Reunidas | 111 | 111 | 6 | 0 | 0 |
| Exolum | 7 | 7 | 2 | 0 | 0 |
| Atos / Eviden | 435 | 435 | 10 | 5 | 0 |

En SuccessFactors, las peticiones de listado incluyen la de `robots.txt`; en Amadeus, la de facetas.

- En todas las empresas, el número de ofertas listadas coincide con el total que anuncia el portal. Hubo 0 errores (`ok=True`). Duración: 2 min 53 s.
- Hubo 12 ofertas relevantes, todas en Madrid, Barcelona o Londres. Por ejemplo: Indra "SENIOR DATA ENGINEER" (Madrid), Telefónica "Data Engineer" (Madrid), MAPFRE "DATA SCIENTIST SENIOR" (Madrid) y Schindler "Business Intelligence & Analytics Specialist" (Alcobendas).
- Corrección tras la prueba: la ubicación salía repetida ("Madrid, ES; Madrid, MD, ES") al unir la del listado con la de la microdata. Ahora se descarta la que ya está contenida en otra más completa.
- Dato de origen sin corregir: Boehringer publica `addressCountry` truncado ("London, UK, Ab"). No afecta al filtro, que busca la ciudad.
- Pendiente: `bootstrap` de las 12 empresas y primera ejecución `monitor` con ellas.

## 9. Ocho empresas más: dry-run real (2026-12-07 17:04, Windows)

`--companies bayer,mutua,once,isdin,redeia,hotusa,dragados,caixabank,zurich`: en 33 segundos, todas las que respondieron listaron exactamente el total que anuncia su portal.

| Empresa | Listadas | Título encaja | Relevantes |
|---|---|---|---|
| Bayer (7 de 8 países con ofertas) | 100 | 0 | 0 |
| Mutua Madrileña | 9 | 0 | 0 |
| ONCE | 23 | 0 | 0 |
| ISDIN | 38 | 0 | 0 |
| Redeia | 44 | 1 | 0 |
| Eurostars (Grupo Hotusa) | 203 | 2 | 0 |
| Dragados | 10 | 0 | 0 |
| CaixaBank | 38 | 2 | 2 (Data Analyst, Barcelona) |
| Zurich | — | — | error TLS: `careers.zurich.com` ya no sirve el portal; queda desactivada |

## 10. Teamtailor, Avature y sitemap con JSON-LD: dry-run real (2026-12-07 17:36–17:39, Windows)

`--companies sap,sanitas,vueling,mercadona`: `ok=True`, 0 errores, 2 min 22 s.

| Empresa | Conector | Listadas | Peticiones de listado | Título encaja | Relevantes |
|---|---|---|---|---|---|
| Sanitas | Teamtailor | 159 | 4 (robots + 2 páginas del feed + una vacía) | 1 | 1 (Especialista en Desarrollo de Proyectos de Inteligencia Artificial, Madrid) |
| Vueling | Teamtailor | 16 | 3 | 1 | 1 (Network Data Analyst, Viladecans - Barcelona) |
| Mercadona | Avature | 299 (= total anunciado) | 51 | 0 | 0 |
| SAP | sitemap + JSON-LD | 1317 | 2 | 54 (por el título de la URL) | 3 (Dublín y Múnich) |

- SAP hace unas 54 peticiones de detalle al día (unos 43 s). Las ofertas con título que encaja pero fuera de tus ciudades no se guardan, así que se vuelven a consultar cada día.
- Estimación de una ejecución completa con las 56 empresas: unos 20 minutos (Workday 13, SuccessFactors 3,5, estas 4 unos 2,5). Cabe en el límite de 30 minutos de la tarea programada.

## 11. Barclays y BNP Paribas: dry-run real (2026-12-08 21:16–21:18, Windows)

| Empresa | Listadas | Peticiones de listado | Título encaja | Relevantes |
|---|---|---|---|---|
| Barclays (Workday) | 493 (= total anunciado) | 25 | 15 | 0 |
| BNP Paribas (6 áreas) | 689 | 70 (robots + 69 páginas, las que indica el paginador) | 49 | 20 (Madrid, Lisboa, Bruselas, Múnich) |

- `ok=True`, 0 errores, 1 min 46 s.
- Base de datos del usuario en ese momento: `baseline` 84, `sent` 7. Ya se han enviado 7 avisos reales en las ejecuciones programadas.
- Corrección tras la prueba: la ubicación de BNP salía repetida ("Madrid, Community of Madrid, Spain; Madrid, ES"). Ahora la del JSON-LD solo se usa si el listado no trae ninguna.
- Observado sin corregir: BNP publica a veces la misma oferta con varias URLs (por ejemplo "Data Analyst HR" y "Data Analyst HR-1", o "Functional Data Engineer - HQ Bruxelles / Brussel / Brussels", una por idioma). Cada URL cuenta como una oferta, así que pueden llegar 2 o 3 avisos de la misma.

## 12. DWS: ¿salen sus ofertas en DBWebsite? (2026-12-08, navegador)

Para cada oferta de `db.wd3…/DWSWebsite` (91), se buscó su requisición en `DBWebsite`. Unas 3 de cada 4 aparecen en los dos sitios; unas 18 solo en DWSWebsite. La mayoría de estas son de la India, pero también hay algunas de Reino Unido o Alemania (por ejemplo "DWS - Senior Team Manager Technology" y varios puestos de riesgos en Londres). DWSWebsite tiene la misma faceta `Country` (España 14, Reino Unido 9, Alemania 7…).

Cambio: la entrada `deutsche_bank` lee ahora los dos sitios (`extra_sites: [DWSWebsite]`) como una sola fuente (`CombinedProvider`). Si una requisición ya ha salido en DBWebsite, no se repite, así que no habrá avisos duplicados. Las ofertas que solo están en DWSWebsite y encajen con los filtros llegarán como nuevas en la próxima ejecución, aunque no lo sean.
