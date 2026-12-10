# Backlog para una versión de producción

Ordenado por impacto. Nada de esto es necesario para validar la POC.

## Fiabilidad
1. **Alertas cuando falla el propio monitor.** Hoy un fallo solo se ve en GitHub Actions (y en el email que GitHub envía al fallar un workflow). Se podría añadir un mensaje de Telegram de resumen o error cuando `report.ok` sea falso.
2. **Detección de cambios de contrato.** Una alerta si una empresa devuelve 0 ofertas listadas varios días seguidos o si su volumen cae de golpe (señal de facetas renombradas o de un site migrado).
3. **Workflows programados inactivos.** En repositorios públicos GitHub desactiva los crons tras 60 días sin actividad. Hay que confirmar si los commits en `job-state` cuentan como actividad o añadir un recordatorio para reactivar el workflow.
4. **CI en push y pull request.** Un workflow aparte con `pytest` (hoy los tests solo corren dentro del job diario).
5. **Copia del estado.** `job-state` guarda el historial de commits de `jobs.db`. Faltaría documentar cómo restaurar una versión anterior y, cuando crezca, considerar una exportación CSV legible.

## Cobertura
6. **Títulos en alemán.** El español ya está activo desde el 7 de diciembre (Ingeniero/a de Datos, Científico/a de Datos, Arquitecto/a de Datos, Ingeniero/a de IA, Inteligencia Artificial, Gobierno del Dato…). Faltarían equivalentes en alemán, como "Datenwissenschaftler" o "Dateningenieur".
7. ~~**Alias de ubicación adicionales.**~~ Hecho el 2026-12-11: cada ciudad incluye los municipios de su área (Boadilla del Monte, Majadahonda, Canary Wharf, Amstelveen, Taufkirchen / Ottobrunn, Oeiras, Kaiseraugst…), ver `config/filters.yaml`.
8. **Exclusión "Beca".** Airbus publica becas con títulos como "#BECA AHE - Technical Data Engineer" que hoy pasan el filtro de título.
9. **Nuevos proveedores.** Ver `docs/ATS_ANALYSIS.md`, secciones 6 a 8. Hechos: Workday, SuccessFactors CSB, Teamtailor, Avature y sitemap con JSON-LD (SAP). Descartados por `robots.txt`: SuccessFactors "clásico" (Naturgy, Sabadell, LaLiga), la API de SmartRecruiters y los portales "Unify" de SuccessFactors (Moeve, BMW, BASF, SEAT/CUPRA, Hyundai). Siguientes candidatos: Oracle (Mahou, Mercedes-Benz) y Siemens (Avature) si se encuentra cómo filtrar por país.
10. **Roche.** Filtrar en servidor con la faceta `locations` (ciudades) si su volumen crece hacia las 2000 ofertas. Hoy se recorre entera (unas 60 peticiones).

10b. **Menos peticiones en SuccessFactors.** Alstom (unas 70 páginas al día) admite filtros de ubicación en la URL de búsqueda en algunos sitios. Se podrían usar donde estén verificados. Otra opción: no pedir el detalle de ofertas cuya ubicación del listado ya descarta el filtro.

## Calidad de las alertas
11. **Resumen diario agrupado** como alternativa a un mensaje por oferta cuando haya muchas novedades.
12. **Cierre de ofertas.** Marcar como cerradas las que dejan de aparecer (`last_seen_at` antiguo) y, si se quiere, avisar.
13. **Fragmento de la descripción** en el mensaje (el detalle ya se descarga; habría que limpiar el HTML de `jobDescription`).
14. **Comandos del bot** (`/pause`, `/status`), que requerirían un proceso con polling o webhook y por tanto infraestructura fuera de Actions.

## Operación
15. **Métricas por ejecución** guardadas en SQLite (tabla `runs`) para ver la evolución del volumen y la latencia.
16. **Configuración validada con un esquema** (pydantic o jsonschema) para dar errores claros si un YAML está mal.
17. **Actualizar las acciones fijadas** (`actions/checkout@v4`, `setup-python@v5`), por ejemplo con Dependabot.
