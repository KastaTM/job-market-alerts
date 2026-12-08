# Análisis de viabilidad: otros ATS además de Workday

Fecha: 7 de diciembre de 2026.

> **Actualización (tarde del 7 de diciembre):** el adaptador de SuccessFactors y Amadeus ya están implementados. Al comprobar portal por portal, 11 de las 16 empresas CSB funcionan y 5 no. El detalle está en la sección 6, que corrige la tabla 2.1 donde difieren.

## 0. Resumen

- **SAP SuccessFactors es viable y es el siguiente proveedor a implementar.** De las 51 empresas de la lista, 16 publican sus ofertas en la plantilla estándar de SuccessFactors (Career Site Builder, CSB). Un único adaptador las cubriría todas.
- La plantilla CSB sirve las ofertas en HTML del servidor, con identificador estable en la URL y metadatos schema.org en cada oferta. No hace falta API privada ni credenciales.
- **Amadeus ya es Workday** (`amadeus.wd502.myworkdayjobs.com`, site `jobs`). Se puede añadir hoy a `companies.yaml` sin tocar código.
- Detrás van **SmartRecruiters** (SAP, con API pública documentada; esfuerzo pequeño) y, si se confirma, **Teamtailor** (Vueling).
- El resto usa plataformas que solo aparecen una vez en la lista (Eightfold, Avature, Phenom, Taleo, Radancy, iCIMS) o portales propios. No compensa un adaptador por empresa ahora mismo.
- **Nestlé** queda excluida: su portal responde con un desafío de Cloudflare (HTTP 403). No se intentará esquivar.
- 19 empresas siguen **sin identificar**, y de otras 2 (Redeia, Línea Directa) solo hay fuentes de terceros. Se dejan así en lugar de suponer la plataforma.

## 1. Cómo se ha identificado cada plataforma

Tres niveles de evidencia, de más a menos fuerte:

| Nivel | Qué significa |
|---|---|
| **V** (verificado) | Se ha consultado el portal en esta sesión (navegador o petición directa) y se ha visto la firma de la plataforma o el contrato funcionando: `/search/`, `/sitemap.xml`, `robots.txt`, API. |
| **U** (patrón de URL) | Las URLs de ofertas indexadas tienen el formato inequívoco de la plataforma. Por ejemplo, CSB usa `/job/<Ciudad>-<Título>-<Región>/<id numérico>/`, con los rótulos "Fecha / Ubicación / Empresa" o "Enviar candidatura ahora »". No se ha consultado el portal directamente. |
| **T** (terceros) | Solo hay una fuente secundaria (agregadores, guías de candidatos). Se marca como "probable". |

Antes de activar una empresa de nivel U o T hay que hacer la misma comprobación que para las de nivel V. Está descrita en la sección 3.4.

## 2. Tabla por empresa

Columnas: plataforma detectada, evidencia y viabilidad con el diseño actual.

### 2.1 SuccessFactors con plantilla estándar (CSB): 16 empresas, objetivo del adaptador

| Empresa | Portal | Evidencia | Viabilidad |
|---|---|---|---|
| Esteve | careers.esteve.com | V: sitemap real, microdata, 10 ofertas; robots bloquea `/services/` | Alta |
| Alstom | jobsearch.alstom.com | V: `/search/` 25 por página; `/sitemap.xml` como feed Google Base (1763 ofertas, unos 18 MB); robots bloquea `/services/` | Alta (usar `/search/`, el feed pesa mucho) |
| BASF | basf.jobs | V | Alta |
| Schindler | job.schindler.com | V | Alta |
| Zurich | careers.zurich.com | V | Alta |
| Boehringer Ingelheim | jobs.boehringer-ingelheim.com | V | Alta |
| Indra | careers.indragroup.com | V | Alta |
| Adidas | jobs.adidas-group.com | U | Alta, si se confirma |
| MAPFRE | jobs.mapfre.com | U (`/job/Majadahonda-.../1271537901`) | Alta, si se confirma |
| Telefónica | jobs.telefonica.com | U, y la propia oferta remite a SuccessFactors | Alta, si se confirma |
| Moeve | jobs.moeveglobal.com (y el antiguo jobs.cepsa.com) | U | Alta, si se confirma. Usar solo el dominio nuevo |
| BMW | jobs.bmwgroup.com (bmwgroup.jobs es el escaparate) | U (`/job/München-.../1389479133/`) | Alta, si se confirma |
| CUPRA / SEAT | jobs.volkswagen-group.com/SEAT | U | Alta, si se confirma. El sitio cuelga de una ruta, no de un dominio propio |
| Técnicas Reunidas | careers.tecnicasreunidas.es | U | Alta, si se confirma |
| Exolum | jobs.exolum.com | U | Alta, si se confirma |
| Atos / Eviden | jobs.atos.net | U (`/job/Amstelveen-.../1190965301/`) | Alta, si se confirma |

### 2.2 SuccessFactors sin la plantilla estándar: fuera del primer adaptador

| Empresa | Qué hay | Evidencia | Viabilidad |
|---|---|---|---|
| Naturgy | Career site "clásico" de SuccessFactors (`career5.successfactors.eu`, páginas "Career Opportunities … Requisition ID") | T, más fragmentos de ofertas indexadas con ese formato | Media-baja. Es otro contrato distinto de CSB |
| Redeia | Probablemente SuccessFactors (empleos.redeia.com) | T | Sin confirmar |
| Heineken | Front propio sobre SuccessFactors | V | Baja: el HTML no es CSB |
| Allianz | Front Phenom sobre SuccessFactors (AZGROUPPROD) | V | Baja: habría que adaptar Phenom |

### 2.3 Otras plataformas identificadas

| Empresa | Plataforma | Evidencia | Viabilidad |
|---|---|---|---|
| **Amadeus** | **Workday** (amadeus.wd502, site `jobs`, faceta `locationCountry`, 122 ofertas) | V (CXS respondió 200) | **Inmediata: solo configuración** |
| SAP | SmartRecruiters (company id `SAPITBusinessSysteme`) | V: API pública, 1366 ofertas, 22 en España | Alta, con un adaptador pequeño |
| (Telefónica Tech) | SmartRecruiters (`telefonicatech`) | U | Filial. Vendría gratis con el adaptador de SmartRecruiters |
| Vueling | Teamtailor (vueling.teamtailor.com) | U | Media-alta. Falta verificar el listado público |
| Ericsson | Eightfold (jobs.ericsson.com/careers) | V | Media. Es la única empresa con Eightfold |
| Siemens | Avature | V | Media-baja. Es la única con Avature |
| Mercedes-Benz | Front propio sobre Oracle Taleo (su aviso de cookies cita `tas-daimler.taleo.net`) | U | Baja |
| IKEA | jobs.ikea.com, con patrón de URL de Radancy/TalentBrew (`/job/<ciudad>/<slug>/24107/<id>`) | U, sin confirmar | Media-baja |
| AXA | Varía por país: Jibe en el Reino Unido, iCIMS (`careers-en-axa.icims.com`), careers.axa.com | U | Baja: varios portales |
| Danone | Front AEM; la candidatura va a iCIMS | V | Baja |
| Ryanair | WordPress propio (careers.ryanair.com). Su cuenta de Workable tiene 0 ofertas | U | Baja: habría que extraer el HTML del sitio |
| Línea Directa | Portal propio (empleo.lineadirecta.com) | T | Sin confirmar |
| Nestlé | Protegido con desafío de Cloudflare (403) | V | **Excluida.** No se esquiva la protección |

### 2.4 Sin identificar: 19 empresas

CaixaBank (caixabankcareers.com es un portal propio con mapa y alertas, pero el ATS que hay detrás no se ha podido ver), Banco Sabadell, Bankinter (publica las ofertas en su blog e InfoJobs), Mutua Madrileña, Sanitas, Mahou San Miguel, ISDIN, Eurostars, Mercadona, Hyundai (jobs.hyundai-europe.com, plataforma sin confirmar), Apple (jobs.apple.com, portal propio; no comprobado en esta sesión), Bayer, AENA, ACS, Dragados, ONCE, Air Europa, Occident (formulario propio de CV) y LaLiga (pool de talento propio).

Redeia y Línea Directa aparecen en las tablas anteriores, pero solo con nivel T.

Para identificarlas haría falta abrir cada portal en el navegador integrado. Cada sitio pide su propia aprobación, así que se deja para cuando se decida incorporarlas.

## 3. Viabilidad de SAP SuccessFactors (CSB)

### 3.1 Contrato público observado

1. **Listado.** `GET https://{host}/search/?q=&startrow={n}` devuelve HTML del servidor con 25 ofertas por página. Cada fila (`tr.data-row` o `div.job-tile-cell`, según la plantilla) trae un enlace `a.jobTitle-link` con el título, la ubicación y a veces la fecha. El total aparece en la propia página.
2. **Feed alternativo.** `GET https://{host}/sitemap.xml` puede ser:
   - un sitemap normal con URLs `/job/<slug>/<id>/`, o
   - un feed Google Base con `g:id`, título, `g:location`, `g:employer` y `g:expiration_date`.

   Con el feed basta una petición al día, pero puede pesar mucho (Alstom ronda los 18 MB).
3. **Detalle.** Cada oferta lleva microdata schema.org (`itemprop` `title`, `datePosted`, `addressLocality`, `addressCountry`), así que la fecha se lee en ISO y no hay que interpretar "27 nov 2025" o "Mar 20, 2025" según el idioma.
4. **Identidad.** El número final de la URL (`/1227474601/`) identifica la publicación. La página suele mostrar además el "Job ID" o "Requisition ID" interno, que puede ir en `id_hints` como ya se hace con Workday.
5. **Restricciones.** El `robots.txt` comprobado (Esteve, Alstom) bloquea `/services/`. Por eso **no se usarán** ni el RSS `/services/rss/job/` ni los endpoints JSON de `/services/…`, aunque existan. `/search/`, `/job/` y `/sitemap.xml` no están bloqueados.

### 3.2 Encaje en el diseño actual

`Pipeline` ya elige el proveedor por el campo `provider` de cada empresa (`build_provider` en `src/pipeline.py`). Filtros, base de datos, bootstrap por empresa, `id_hints` y Telegram no cambian. Bastaría con:

- `src/providers/successfactors.py` con `list_postings()` (paginar `/search/`, o leer el feed si es Google Base y pesa poco) y `enrich()` (detalle con microdata), solo para las ofertas nuevas que pasen el filtro de título, como en Workday.
- Una rama `successfactors` en `build_provider`.
- Una entrada por empresa, por ejemplo:
  ```yaml
  - key: esteve
    name: Esteve
    provider: successfactors
    base_url: https://careers.esteve.com
  ```
- Fixtures HTML reales (una página de `/search/` y una de detalle por variante de plantilla) y tests con el mismo `FakeSession`.
- Una comprobación de `robots.txt` por host al empezar cada ejecución (`urllib.robotparser`, sin dependencias nuevas).

El filtro por país se hace en cliente con la ubicación del listado. Muchos sitios CSB aceptan facetas en la URL (por ejemplo `optionsFacetsDD_country`), pero el nombre varía por sitio. Se activaría solo donde se compruebe, como con las facetas de Workday.

### 3.3 Volumen y riesgos

- **Volumen.** Una petición por cada 25 ofertas, más un detalle por oferta nueva relevante. Alstom (unas 1760 ofertas) serían unas 71 páginas, alrededor de un minuto con 0,5 s de pausa. La mayoría de sitios tiene menos de 500 ofertas.
- **Plantillas.** Hay al menos dos maquetaciones del listado (tabla y tarjetas). El parser debe aceptar ambas y fallar de forma visible (`ProviderError`) si no encuentra filas cuando el total es mayor que cero.
- **Sitios que cuelgan de una ruta.** CUPRA/SEAT vive en `jobs.volkswagen-group.com/SEAT/`, así que `base_url` debe admitir una ruta.
- **Bloqueos.** No se ha probado si estos hosts bloquean las IP de GitHub Actions como hace Workday. Da igual: la ejecución ya es local, en Windows.
- **Lo que no se hará.** No se falseará el user-agent, no se usarán las rutas que robots bloquea y no se esquivarán protecciones anti-bot.

### 3.4 Comprobación previa a activar cada empresa

Para cada host, desde el PC y con unas 4 peticiones:

1. Leer `robots.txt`.
2. Pedir `/search/?q=&startrow=0`: ¿responde 200 y hay filas?
3. Pedir `/sitemap.xml`: ¿es sitemap o feed, y cuánto pesa?
4. Abrir una oferta: ¿lleva microdata con `datePosted`?

Después, `--mode dry-run --companies <clave>` y `bootstrap` de esa empresa, igual que con las de Workday.

### 3.5 Esfuerzo estimado

Un módulo de unas 200 líneas más los tests, similar a `workday.py`. Lo que más trabajo da es reunir fixtures reales de las dos plantillas. No requiere credenciales ni acciones externas más allá de las peticiones públicas de lectura.

## 4. Orden recomendado

| Paso | Qué | Empresas que añade | Coste |
|---|---|---|---|
| 0 | Añadir Amadeus a `companies.yaml` (Workday) | 1 | Solo configuración |
| 1 | Adaptador SuccessFactors CSB | Hasta 16 (7 verificadas y 9 por confirmar) | Medio |
| 2 | Adaptador SmartRecruiters (API pública `api.smartrecruiters.com/v1/companies/{id}/postings`) | SAP (y Telefónica Tech) | Bajo |
| 3 | Teamtailor, tras verificar su listado público | Vueling | Bajo, si se confirma |
| 4 | Identificar las 19 empresas pendientes y confirmar las 2 de nivel T | Por determinar | Bajo por empresa (navegador) |
| 5 | Eightfold, Avature, Phenom, Taleo, Radancy, iCIMS, SuccessFactors clásico | Una empresa cada uno | Medio por plataforma, poco retorno |
| — | Nestlé | — | Excluida (Cloudflare) |

## 5. Estado

- **Implementado:** ver la sección 6.
- **Verificado:** las plataformas marcadas con V en la sección 2; el contrato CSB en Esteve y Alstom (listado, sitemap, microdata, robots); la API de SmartRecruiters de SAP; el CXS de Amadeus.
- **Pendiente:** confirmar las 9 empresas CSB de nivel U, Vueling y las de nivel T; identificar las 19 sin plataforma conocida.

## 6. Implementación y verificación portal a portal (7 de diciembre, tarde)

Con el navegador integrado se ha consultado cada portal: `robots.txt`, la primera página de `/search/` y la primera oferta. Son unas 4 peticiones por portal.

### 6.1 Compatibles: 11 empresas, añadidas a `config/companies.yaml`

| Empresa | Ofertas (aprox.) | Plantilla | Microdata de la oferta |
|---|---|---|---|
| Alstom | 1750 | tabla | `streetAddress` ("Cairo, EG") y fecha |
| Esteve | 10 | tarjetas | localidad, país y fecha |
| Schindler | 915 | tabla | localidad, país y fecha |
| Boehringer Ingelheim | 640 | tarjetas | localidad, país y fecha |
| Indra | 600 | tabla (en español) | localidad, país y fecha |
| adidas | 920 | tabla, 50 por página | solo título: **sin fecha ni dirección**. La ubicación sale del listado |
| MAPFRE | 90 | tabla (en español) | localidad, país y fecha |
| Telefónica | 180 | tabla, 15 por página | `streetAddress` es solo "ES". La ciudad sale del listado |
| Técnicas Reunidas | 110 | tabla | `streetAddress` es solo "ES". La ciudad sale del listado |
| Exolum | 7 | tarjetas | localidad, país y fecha |
| Atos / Eviden | 430 | tabla, 50 por página | `streetAddress` y fecha |

Como algunos portales solo ponen el país en la microdata, el adaptador une las ubicaciones del listado y las del detalle.

### 6.2 No compatibles con el adaptador

| Empresa | Motivo |
|---|---|
| Moeve, BMW, BASF | Usan la plantilla "Unify": `/search/` devuelve la página sin ofertas y el navegador las carga desde `/services/`, que `robots.txt` prohíbe. La página de la oferta tampoco trae microdata (Moeve). Su `sitemap.xml` lista las URLs, pero sin título ni ubicación, y el título solo se ve ejecutando JavaScript. |
| SEAT / CUPRA | `jobs.volkswagen-group.com/SEAT/search/` no trae resultados en el HTML. Solo enlaza el RSS de `/services/`, que también está prohibido. |
| Zurich | El navegador integrado no pudo abrir careers.zurich.com, ni siquiera con permiso. Queda sin verificar. |

### 6.3 Coste por ejecución

Las 11 empresas suman unas 210 páginas de listado al día, con 0,5 s de pausa entre páginas del mismo portal. A eso se suma una petición de detalle por cada oferta cuyo título encaja y que todavía no está guardada. SuccessFactors no tiene filtro de país en servidor, así que las ofertas de títulos relevantes de otros países se vuelven a consultar cada día; en Alstom son unas 20. En la prueba real, las 12 empresas nuevas tardaron 2 min 53 s, lejos del límite de 30 minutos de la tarea programada.

### 6.4 Estado

- **Implementado:** `src/providers/successfactors.py`, `src/providers/http.py` (reintentos comunes, también para Workday), la rama en `build_provider`, 28 tests nuevos con extractos reales de Alstom y Esteve (`tests/fixtures/successfactors/`), Amadeus y las 11 empresas en la configuración.
- **Verificado:** el contrato de cada portal de la tabla 6.1 desde el navegador; los tests (138 en verde).
- **Verificado en real (dry-run desde el PC):** las 12 empresas listan exactamente el total que anuncia su portal, sin errores, en 2 min 53 s. Detalle en `docs/VALIDATION_REPORT.md`, sección 8.
- **Pendiente:** `bootstrap` de las 12 empresas.

## 7. Las 19 empresas sin identificar, y Redeia y Línea Directa (7 de diciembre, tarde)

Cada portal se ha abierto en el navegador integrado, buscando la firma de la plataforma en el HTML, los recursos y los enlaces. En los SuccessFactors se ha hecho la misma comprobación de la sección 6, y en los Workday, una consulta al CXS.

### 7.1 Añadidas a `config/companies.yaml`

| Empresa | Plataforma | Portal | Comprobado |
|---|---|---|---|
| Bayer | Workday | bayer.wd103, site `bayer_external_career_site`, faceta `country` | CXS 200, 394 ofertas; en los países objetivo: Alemania 84, España 7, Países Bajos 5… |
| Mutua Madrileña | Workday | mutua.wd103, site `carrerasprofesionalesexternosmm` | CXS 200, 9 ofertas, sin faceta de país |
| ONCE | Workday | once.wd103, site `once_portal_empleo` | CXS 200, 23 ofertas. Su web empleo.once.es enlaza también a un tenant de pruebas (`impl-wd103`) que no se usa |
| ISDIN | SuccessFactors CSB | jobs.isdin.com | 38 ofertas, tarjetas, microdata con `streetAddress` y fecha |
| Redeia | SuccessFactors CSB | talento.carrerasenred.com | 44 ofertas, tabla de 30 por página sin columna de ubicación; la ubicación sale de la microdata |
| Eurostars | SuccessFactors CSB | jobs.grupohotusa.com (todo el Grupo Hotusa) | 203 ofertas, 10 por página |
| Dragados | SuccessFactors CSB | careers.appservicedg.com ("Grupo Dragados") | 10 ofertas |
| CaixaBank | SuccessFactors CSB (por las URLs indexadas `/go/...` y `j2w`) | caixabankcareers.com | El navegador integrado se niega a abrirlo, pero el dry-run real lista 38 ofertas sin errores |
| Zurich (del grupo 3) | — | careers.zurich.com | **Desactivada:** el servidor rechaza la conexión TLS (`TLSV1_UNRECOGNIZED_NAME`), así que ese host ya no sirve el portal. Falta encontrar el portal actual |

### 7.2 Identificadas, pero necesitan un conector nuevo

| Empresa | Plataforma | Evidencia |
|---|---|---|
| Banco Sabadell | SuccessFactors "clásico" | sabadellcareers.com enlaza a `career2.successfactors.eu/career?company=…&career_ns=job_listing_summary`. Los programas comerciales van por Aplygo |
| LaLiga | SuccessFactors "clásico" | `career2.successfactors.eu/career?company=liganacion` |
| Bankinter | Cornerstone OnDemand | `bankinter.csod.com/ux/ats/careersite/6/home` |
| Mercadona | Avature | `mercadona.avature.net/es_ES/Careers` |
| Mahou San Miguel | Oracle Recruiting Cloud | `fa-exox-saasfaprod1.fa.ocs.oraclecloud.com/hcmui/candidateexperience/es/sites/CX_1001` |
| Sanitas | Teamtailor | empleo.sanitas.es (21 enlaces a ofertas en la portada) |
| Air Europa | Bizneo | vacantes.aireuropa.com |
| Apple | Portal propio | jobs.apple.com renderiza en servidor con los datos embebidos; no tiene `robots.txt` (404) |
| Hyundai | SuccessFactors "Unify" | jobs.hyundai-europe.com: mismo caso que Moeve, BMW o BASF (sección 6.2). No es compatible |

### 7.3 Sin portal de ofertas aprovechable

| Empresa | Qué hay |
|---|---|
| AENA | empleo.aena.es: convocatorias de empleo público, no ofertas al uso |
| Occident | Páginas propias de captación comercial (agentes, corredores, tiempo parcial), sin buscador de ofertas |
| ACS | La web del grupo no tiene portal. Cada filial tiene el suyo; Dragados ya está añadida |
| Línea Directa | Según fuentes de terceros, portal propio en empleo.lineadirecta.com. El navegador no pudo abrirlo y la web corporativa devolvía 502 |

### 7.4 Plataformas que más se repiten entre las empresas pendientes

| Plataforma | Empresas | Prioridad propuesta |
|---|---|---|
| SuccessFactors "clásico" | Naturgy, Sabadell, LaLiga | 1 |
| Teamtailor | Sanitas, Vueling | 2 |
| Avature | Mercadona, Siemens | 3 |
| SmartRecruiters | SAP | 4 (API pública, poco esfuerzo) |
| Oracle (Recruiting Cloud / Taleo) | Mahou, Mercedes-Benz | 5 |
| Otras con una sola empresa (Cornerstone, Bizneo, Eightfold, Phenom, iCIMS, Radancy, Apple) | 1 cada una | después |

## 8. Cuatro conectores nuevos (7 de diciembre, tarde)

| Conector previsto | Resultado | Motivo |
|---|---|---|
| SmartRecruiters (SAP) | **Hecho por otra vía:** `sitemap_jsonld` | `api.smartrecruiters.com/robots.txt` prohíbe todo (`Disallow: /`) salvo a LinkedInBot. En cambio, `jobs.sap.com/robots.txt` lo permite todo menos las búsquedas (`/*?q=`…). `jobs.sap.com/en/jobs/sitemap.xml` lista las ~1300 ofertas en una petición y cada oferta lleva un `JobPosting` en JSON-LD |
| SuccessFactors "clásico" (Naturgy, Sabadell, LaLiga) | **No viable** | `career2/career5.successfactors.eu/robots.txt`: `Disallow: /` |
| Teamtailor (Sanitas, Vueling) | **Hecho** | Feed `/jobs.rss` con paginación por `offset` (100 por petición), título, fecha y ubicaciones. `robots.txt` solo bloquea rutas privadas |
| Avature (Mercadona, Siemens) | **Hecho para Mercadona** | Búsqueda HTML a 6 resultados por página (el parámetro de tamaño se ignora); ~300 ofertas, unas 50 peticiones. Siemens muestra "999+" y su filtro de país se carga con JavaScript sin identificadores visibles: recorrerla entera serían cientos de peticiones al día, así que queda fuera |

Además, `urllib.robotparser` no entiende los comodines `*` y `$` (por ejemplo `Disallow: /*?q=` en SAP o `Disallow: /*/Careers/*qtvc=` en Avature). Ahora todos los adaptadores usan `RobotsPolicy` (`src/providers/http.py`), que los aplica según el RFC 9309: gana la regla más larga y, en caso de empate, `Allow`.

**Estado:** implementado, probado (191 tests) y verificado con un dry-run real desde el PC: 4 empresas, 0 errores, 5 ofertas relevantes. Detalle en `docs/VALIDATION_REPORT.md`, sección 10.

## 9. BNP Paribas y Barclays (8 de diciembre)

| Empresa | Plataforma | Comprobado | Cómo se añade |
|---|---|---|---|
| Barclays | Workday (`barclays.wd3`, site `External_Career_Site_Barclays`). La web search.jobs.barclays es un escaparate de Radancy que enlaza a ese Workday | CXS 200, 493 ofertas; las facetas no incluyen el país | Solo configuración, sin filtro de país (unas 25 páginas) |
| BNP Paribas | Web propia group.bnpparibas. Detrás está Avature (`bwelcome.hr.bnpparibas`), pero sin búsqueda pública (`/SearchJobs` da 404) | HTML de servidor, 10 ofertas por página y unas 278 páginas en total. Los filtros de área (`form[domain][]`) van en la URL y funcionan con `page`. Las páginas pasado el final repiten resultados, así que manda el paginador. Cada oferta lleva un `JobPosting` en JSON-LD | Conector nuevo `bnpparibas`, limitado a 6 áreas (Data Analytics, Data Management, Digital transformation and data, Digital IT, Information technology y Technology): unas 70 páginas |

Sobre el `robots.txt` de BNP: prohíbe parámetros como `?q=`, `?domain=`, `?NumPage` y `?categories=`, pero no `form[...]` ni `page`. El adaptador comprueba cada URL con `RobotsPolicy`. Aun así, `?domain=` sugiere que no quieren que se rastreen los listados filtrados por área con su antiguo parámetro. Si se prefiere no usar el filtro, la alternativa es recorrer las ~278 páginas al día; vaciar `domains` en la configuración lo hace.

**Estado:** implementado, con tests (196) y verificado con un dry-run real: Barclays lista 493 ofertas y BNP 689 (20 relevantes), sin errores. Detalle en `docs/VALIDATION_REPORT.md`, sección 11.
