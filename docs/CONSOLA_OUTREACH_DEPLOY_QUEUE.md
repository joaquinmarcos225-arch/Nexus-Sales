# Cola de deploy — Consola / Outreach (dic 2025)

Cambios hechos en local. **Subir de a un bloque**, `npm run build` en `frontend/`, luego `git push` + `npx vercel deploy --prod --yes` desde `frontend/`. Sin Railway salvo que falle algo backend (acá solo frontend).

## Bloques

| # | Qué | Archivos | Estado |
|---|-----|----------|--------|
| 1 | **Resumen Consola:** sacar Pulso, Base/reuniones analytics, variante, inteligencia; dejar Métricas colapsables + qué canal convierte + Tu día | `frontend/src/pages/dashboard/DashboardOverview.jsx` | prod 2025-12-21 (`8b374e0`) |
| 2 | **Campañas:** sacar secciones Qué variante / Qué está funcionando / Respuestas inbound (aprendizaje) | `frontend/src/pages/CampanasPage.jsx` | prod 2025-12-21 (`9702e83`) |
| 3 | **Título único:** en pestaña Outreach (y Go-live) un solo `h1`; descripción en layout; sacar `PageHeader` duplicado | `DashboardLayout.jsx`, `DashboardSectionOutreach.jsx`, `DashboardSectionGoLive.jsx` | prod 2025-12-21 (`8d48cd4`) |
| 4 | **Outreach:** sacar variante A/B, message learning e inbound learning del tab | `DashboardSectionOutreach.jsx` | prod 2025-12-21 (`8d48cd4`) |
| 5 | **Rosca mensajes por canal:** color por canal (LI azul, mail `#EA4335`, WA verde) | `funnelInsightUi.jsx`, `DashboardSectionOutreach.jsx` | prod 2025-12-21 (`8d48cd4`) |
| 6 | **Gráfico campañas:** reemplazar scatter por barras horizontales tasa respuesta; barras finas; lista con scroll `max-h-64` si >6 campañas | `DashboardSectionOutreach.jsx` | prod 2025-12-21 (`8d48cd4`) |

## Orden de deploy recomendado (menor riesgo)

1. Bloque **1** (solo Resumen)
2. Bloque **2** (solo Campañas)
3. Bloques **3–6** juntos en un commit (mismo archivo Outreach; evita estados rotos a medias)

Actualizar la columna **Estado** a `prod YYYY-MM-DD` al terminar cada deploy.

## Smoke rápido post-deploy

- `/dashboard` — carga Resumen, sin bloques viejos, link Outreach ok
- `/dashboard/outreach` — un título, funnel canal, rosca colores, barras scroll
- `/campanas` — sin secciones de aprendizaje IA
- `/dashboard/go-live` — un título Go-live