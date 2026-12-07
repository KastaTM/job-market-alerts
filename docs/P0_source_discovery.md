# P0 — Source Discovery

Fecha de verificación: **2026-12-07** (llamadas reales a la API pública desde un navegador, sin cookies, `credentials: omit`).

## 1. Portales identificados

| Empresa | Portal oficial (cómo se identificó) | Plataforma | Host | Tenant | Site |
|---|---|---|---|---|---|
| Airbus | Enlace "Job search" de airbus.com/careers | Workday | `ag.wd3.myworkdayjobs.com` | `ag` | `Airbus` |
| BBVA | Botón "Check out all our open positions" de bbva.com/en/careers | Workday | `bbva.wd3.myworkdayjobs.com` | `bbva` | `BBVA` |
| Repsol | Enlace "See all vacancies" de repsol.com/en/careers | Workday | `repsol.wd3.myworkdayjobs.com` | `repsol` | `Repsol` |
| Roche | careers.roche.com es un front-end Phenom; el tenant Workday se localizó y se verificó por API (`externalUrl` y `jobReqId` con formato de Roche). El enlace directo desde careers.roche.com **no** se comprobó. | Workday (backend) | `roche.wd3.myworkdayjobs.com` | `roche` | `roche-ext` |
| bp | careers.bp.com es un front-end propio; las requisiciones `RQxxxxxx` coinciden con el tenant Workday | Workday (backend) | `bpinternational.wd3.myworkdayjobs.com` | `bpinternational` | `bpCareers` |

Conclusión: **las 5 empresas comparten el mismo contrato** y las cubre un único adaptador (`WorkdayProvider`) configurado por YAML.

## 2. Contrato verificado

### Listado
```
POST https://{host}/wday/cxs/{tenant}/{site}/jobs
Content-Type: application/json
Accept-Language: en-US

{"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": ""}
```
Respuesta: `{"total": int, "jobPostings": [...], "facets": [...], "userAuthenticated": false}`.

Cada elemento de `jobPostings`:
```json
{"title": "...", "externalPath": "/job/<loc>/<slug>_<REQ>", "locationsText": "Madrid | 6 Locations",
 "postedOn": "Posted 4 Days Ago", "bulletFields": ["<REQ>", ...]}
```

### Detalle
```
GET https://{host}/wday/cxs/{tenant}/{site}{externalPath}
```
`jobPostingInfo` contiene `title`, `location`, `additionalLocations[]`, `startDate` (YYYY-MM-DD), `jobReqId`, `externalUrl`, `country.descriptor`, `jobDescription` (HTML).

### Campos solicitados → origen

| Campo | Origen |
|---|---|
| Identificador de la oferta / requisición | `jobPostingInfo.jobReqId` (en el listado, `bulletFields[0]` en los 5 tenants) |
| Empresa | configuración |
| Título | `title` |
| Ubicaciones | `location` + `additionalLocations` (el listado solo da `locationsText`, que puede ser "6 Locations") |
| Fecha de publicación | `startDate` del detalle (el `postedOn` del listado es relativo y depende del idioma) |
| URL oficial | `externalUrl` |
| Primera detección | la registra la base de datos |

## 3. Comportamientos de la API que condicionan el diseño (verificados)

1. **`limit` máximo = 20.** `limit: 50` → `HTTP 400`.
2. **`total` solo en la primera página.** En `offset > 0` llega `total: 0`.
3. **Ventana de 2000 resultados.** Sin filtros, Airbus devuelve `total: 2000` y en `offset >= 2000` la API **vuelve a servir la primera página** (mismos IDs que `offset 0`) en lugar de una lista vacía. Por eso la paginación termina en `min(total, 2000)` y no en "página vacía".
4. **Facetas por tenant.** El filtro de país se llama distinto según el tenant:
   - `locationCountry` (anidada en `locationMainGroup`): Airbus, BBVA, bp.
   - `Country` (nivel superior): Repsol.
   - Roche: `locationMainGroup > locations`, que mezcla ciudades y países ("Basel", "Madrid", "Spain"…), así que no se usa.
   - Los IDs de país coinciden entre tenants (p. ej. España `bd34c524…` en Airbus, BBVA y Repsol), pero el adaptador los resuelve por nombre en cada ejecución para no depender de ello.
5. **El filtro de país incluye ofertas multiubicación.** Con Airbus filtrado por España aparece "ML Engineer, Model Development" (sede en Taufkirchen/Ottobrunn, Alemania) porque tiene Getafe como ubicación adicional.
6. **Idioma.** Sin `Accept-Language` el texto sale en el idioma del cliente ("Publicado hoy", "Ubicaciones: 6"). El adaptador envía siempre `en-US`.
7. **Acceso.** La API responde sin cookies ni autenticación. El `robots.txt` de Workday (p. ej. el de Repsol) no excluye `/wday/cxs/`.
8. **ID de publicación frente a requisición.** Una misma requisición puede publicarse varias veces (`..._RQ116588-1`, `..._JR10434463-1`) y el ID de Roche lleva guion (`202612-130923`), así que no se deduce la identidad del `externalPath`: se usa `jobReqId`.

## 4. Volumen observado (2026-12-07)

| Empresa | Total sin filtro | Con filtro de 8 países | Peticiones aprox. por ejecución |
|---|---|---|---|
| Airbus | ≥2000 (tope) | 1065 | 1 + 54 páginas + detalles |
| BBVA | 539 | 34 | 1 + 2 + detalles |
| Repsol | 54 | 21 (solo España/Portugal tienen ofertas) | 1 + 2 + detalles |
| Roche | 1198 | (sin filtro) | 60 + detalles |
| bp | 180 | 35 | 1 + 2 + detalles |

Países objetivo: Spain, Germany, United Kingdom, Belgium, Netherlands, Portugal, Ireland, Switzerland (cubren las 13 ciudades).

## 5. Riesgos y notas

- **No verificado desde Python ni desde GitHub Actions**: el entorno de desarrollo no tiene salida a Internet. Las pruebas reales se hicieron desde un navegador. Hay que confirmar en la primera ejecución `dry-run` de GitHub Actions que Workday acepta el `User-Agent` del script.
- Contratos no oficiales: Workday no documenta la API CXS para terceros y puede cambiarla. El adaptador valida la forma de la respuesta y falla de forma explícita (`ProviderError`).
- Airbus tiene ofertas de la zona de Múnich con ubicación "Taufkirchen / Ottobrunn", que el alias "Munich" no cubre. Se puede añadir como alias si interesa.
- Repsol y BBVA publican títulos en español o portugués ("Analista de Dados"). Los equivalentes están comentados en `config/filters.yaml`.

## 6. Ampliación a 33 empresas (2026-12-07, tarde)

Se verificó en directo cada candidato con la misma sonda (`POST /wday/cxs/{tenant}/{site}/jobs`, sin cookies). Cuando el site no se conocía, se localizó desde la web oficial de empleo de la empresa o probando nombres de site en su tenant.

### 6.1 En Workday (añadidas a `config/companies.yaml`)

| Empresa | Host | Site | Ofertas | Faceta de país usada |
|---|---|---|---|---|
| Deutsche Bank / **DWS** | `db.wd3` | `DBWebsite` | 1200 | `Country` |
| ING | `ing.wd3` | `ICSGBLCOR` | 600 | — (no tiene) |
| Alantra | `alantra.wd3` | `Alantra` | 49 | `locationCountry` |
| Mastercard | `mastercard.wd1` | `CorporateCareers` | 473 | — (no tiene) |
| Morningstar | `morningstar.wd5` | `Morningstar` | 157 | `locationCountry` |
| IQVIA | `iqvia.wd1` | `IQVIA` | 1971 | `Location_Country` (obligatoria, cerca del tope) |
| Johnson & Johnson | `jj.wd5` | `JJ` | 1464 | — (no tiene) |
| AstraZeneca | `astrazeneca.wd3` | `Careers` | 1241 | — (no tiene) |
| HP Inc. | `hp.wd5` | `ExternalCareerSite` | 883 | `Location_Country` |
| Dow Jones | `dowjones.wd1` | `Dow_Jones_Career` | 188 | — (no tiene) |
| Clarivate | `clarivate.wd3` | `Clarivate_Careers` | 140 | — (no tiene) |
| Autodesk | `autodesk.wd1` | `Ext` | 6 | — |
| Adobe | `adobe.wd5` | `external_experienced` | 281 | `locationCountry` |
| Salesforce | `salesforce.wd12` | `External_Career_Site` | 1517 | `CF_-_REC_-_LRV_-_Job_Posting_Anchor_-_Country_from_Job_Posting_Location_Extended` |
| Kyndryl | `kyndryl.wd5` | `KyndrylProfessionalCareers` | **0** | — |
| Hitachi Energy | `hitachi.wd1` | `hitachi` | ≥2000 (tope) | `locationCountry` (obligatoria) |
| dentsu / Merkle | `dentsuaegis.wd3` | `DAN_GLOBAL` | 754 | `locationCountry` |
| Santander | `santander.wd3` | `SantanderCareers` | 954 | `locationCountry` |
| Ferrovial | `ferrovial.wd3` | `Ferrovial_Career_Site` | 546 | `locationCountry` |

Notas:
- **DWS** publica en el site de Deutsche Bank: una búsqueda de "DWS" en `DBWebsite` devuelve 155 ofertas con títulos que empiezan por "DWS". Queda cubierta por la entrada "Deutsche Bank / DWS".
- **Hitachi Energy** usa el site común del grupo Hitachi, así que pueden aparecer ofertas de otras empresas del grupo.
- **Kyndryl**: el site oficial existe, pero ese día no tenía ninguna oferta, tampoco en su propia web.
- **Morningstar** tiene además los sites `Americas` (1 oferta) y `EMEA` (0). Se usa `Morningstar`, el que agrupa las ofertas.
- **Autodesk**: el site oficial `Ext` solo tenía 6 ofertas ese día.

### 6.2 Nuevo hallazgo de contrato: `bulletFields` no siempre es la requisición

En Ferrovial, `bulletFields[0]` es el nombre del centro ("Ferrovial Headquarters"), no la requisición. El adaptador usaba ese campo como identidad en el listado y habría fusionado todas las ofertas de Ferrovial en una. Corregido: la identidad dentro de una ejecución es el `externalPath`, que es único, y la identidad almacenada sigue siendo `jobReqId`, tomado del detalle. Para reconocer ofertas ya guardadas sin pedir su detalle se usan "pistas" de ID: el sufijo del path, el sufijo sin `-N` y `bulletFields[0]`. Lo cubren tests con el caso real de Ferrovial.

### 6.3 Corrección: cinco empresas que sí usan Workday

En la primera pasada se dieron por "portal propio" cinco empresas sin buscar su tenant Workday. El usuario aportó las URLs y se verificaron en directo:

| Empresa | Host | Site | Ofertas | Faceta de país |
|---|---|---|---|---|
| Iberdrola | `iberdrola.wd3` | `Iberdrola` | 215 | `locationCountry` (incluye ScottishPower y Avangrid) |
| Mango | `mango.wd3` | `Mango_Work_Your_Passion` | 1444 | `locationCountry` |
| Visa | `visa.wd5` | `Visa` | 956 | `locationCountry` |
| Enagás | `enagas.wd3` | `Portal_Externo` | 36 | — (no tiene) |
| ACCIONA | `acciona.wd3` | `ACCIONA_Employment_Channel` | 556 | `Country` (nivel superior) |

Detalle de contrato nuevo: **el listado de Mango no trae `locationsText`**, y sus `bulletFields` son ciudad, región y tipo de contrato. Funciona porque el filtro de título va primero y las ubicaciones salen del detalle. Hay un test con el caso real. Lección: antes de dar una empresa por "sin Workday", comprobar si existe `{empresa}.wdN.myworkdayjobs.com`.

### 6.4 Las tres últimas también usan Workday

Buscando directamente `{empresa}.wdN.myworkdayjobs.com` se encontraron y verificaron:

| Empresa | Host | Site | Ofertas | Faceta de país |
|---|---|---|---|---|
| Almirall | `almirall.wd3` | `External` | 62 | `locationCountry` |
| El Corte Inglés | `elcorteingles.wd3` | `Ext` | 403 | `locationCountry` |
| NN Group | `nngroup.wd3` | `WDExternal` | 192 | `locationCountry` |

En NN Group, `bulletFields[0]` es el tipo de contrato ("Permanent"), otro caso que cubre la corrección de 6.2.

Resultado: **las 33 empresas pedidas están en Workday**, en 32 entradas de configuración, porque DWS va dentro de Deutsche Bank.

Nota sobre el método: `https://{cualquier-cosa}.wd3.myworkdayjobs.com/` responde 406 tanto si el tenant existe como si no, así que no sirve para comprobar si una empresa está en Workday. Lo fiable es encontrar un enlace real a una oferta o probar la API con el site correcto.
