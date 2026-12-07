# Nexus Sales — Frontend

SPA React (Vite + Tailwind). La documentación principal del proyecto está en la [raíz del repo](../README.md).

## Comandos

```bash
npm install
cp .env.example .env
npm run dev      # desarrollo
npm run build    # producción → dist/
npm run preview  # preview del build local
```

## Variables

| Variable | Descripción |
|----------|-------------|
| `VITE_API_URL` | URL del backend FastAPI (debe coincidir con el puerto de uvicorn) |

En dev, Vite hace proxy al API para evitar CORS. Ver comentarios en `.env.example`.

## Pruebas E2E (API mockeada, sin Prospeo real)

Requisitos: **Node 20+**, **Google Chrome** instalado (el runner usa `channel: 'chrome'`).

Desde `frontend/`:

```bash
npm install
npm run test:e2e
```

El script `test:e2e` ejecuta `node scripts/run-e2e.mjs`, que:

1. Si no hay servidor en `http://127.0.0.1:5173`, hace `vite build --mode e2e` y levanta preview (`scripts/e2e-web-server.mjs`).
2. Corre los escenarios con Playwright (login, Explorar/ICP, Pipeline, LinkedIn LI-SAFE, integraciones, errores 4xx/5xx).

Build E2E usa `.env.e2e` + overrides en `vite.config.js` (`VITE_API_URL=same`) para que los mocks intercepten en el mismo origen.

Alternativa (specs Playwright): `npm run test:e2e:playwright` — puede colgar en algunos entornos Windows; preferir `npm run test:e2e`.

Unitarios frontend: `npm run test:unit`.

## Producción

Build con `VITE_API_URL` apuntando al API público. Ver [docs/PRODUCTION.md](../docs/PRODUCTION.md).
