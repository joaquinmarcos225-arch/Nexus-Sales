# Deploy 3-2-1 (prod)

Rutina del equipo para **no** subir a producción sin portero y **no** dejar front/API desfasados.

## Los tres pasos

| # | Paso | Quién / dónde |
|---|------|----------------|
| **3** | **Push a `main`** | `git push origin main` (código en GitHub) |
| **2** | **Blindaje verde** | Local: `.\scripts\deploy-321.ps1` · CI: GitHub Actions en el push |
| **1** | **Un deploy prod** | **Ideal:** Vercel + Railway conectados al repo (auto). **Emergencia:** `.\scripts\deploy-321.ps1 -Deploy` |

Mnemotecnia: **no llegues a prod sin 3 y 2; el 1 es una sola oleada (front + API).**

## Flujo normal (recomendado)

1. Desarrollás en local.
2. **`.\scripts\deploy-321.ps1`** (sin flags) → blindaje + aviso de git.
3. Commit + **`git push origin main`**.
4. GitHub Actions: backend + frontend build (misma idea que blindaje).
5. **Vercel** despliega el proyecto `frontend` → `https://nexus.costguard.com.ar`
6. **Railway** despliega el servicio `api` (root `backend/`) → `https://api-production-21aa.up.railway.app`
7. Smoke rápido:
   - `GET /health` → 200
   - Abrir `/login` (hard refresh) y un flujo crítico si tocaste outreach.

## Emergencia (auto-deploy no corrió)

Solo si el paso 2 ya está verde:

```powershell
.\scripts\deploy-321.ps1 -Deploy
```

Solo front o solo API:

```powershell
.\scripts\deploy-321.ps1 -Deploy -VercelOnly
.\scripts\deploy-321.ps1 -Deploy -RailwayOnly
```

## Conectar auto-deploy (una vez)

- **Vercel:** proyecto `frontend`, producción en `nexus.costguard.com.ar`. En dashboard: Git → repo `Nexus-Sales`, rama `main`, root **`frontend`**. O CLI: `cd frontend && npx vercel git connect`.
- **Railway:** servicio `api`, watch **`backend/`** (o Dockerfile en `backend`), deploy on push `main`. Ver dashboard del proyecto Railway.

Sin esto, cada release depende de `-Deploy` manual (válido, pero no es el objetivo).

## Qué no hace 3-2-1

- No reemplaza pruebas manuales (Gmail, LinkedIn, WhatsApp).
- No hace commit ni push por vos (salvo que uses otras herramientas).
- No despliega extensión Chrome (proceso aparte).

## Referencias

- Blindaje: [README.md](./README.md) · `scripts/run-blindaje.ps1`
- Checklist producto: [../DEPLOY_CHECKLIST.md](../DEPLOY_CHECKLIST.md)