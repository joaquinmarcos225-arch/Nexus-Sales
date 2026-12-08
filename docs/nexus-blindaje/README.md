# Nexus blindaje

Portero **local** (y en CI) antes de subir cambios o deployar. No reemplaza pruebas manuales en prod; reduce el riesgo de romper lo crítico.

## Correr

Windows (desde la raíz del repo):

```powershell
.\scripts\run-blindaje.ps1
```

Solo backend:

```powershell
.\scripts\run-blindaje.ps1 -SkipFrontend
```

Linux / macOS:

```bash
chmod +x scripts/run-blindaje.sh
./scripts/run-blindaje.sh
```

## Qué ejecuta

1. Import de `app.main` (el API arranca en Python).
2. Pytest sobre la lista en `scripts/blindaje-tests.txt`.
3. `npm run build` en `frontend/` (salvo `-SkipFrontend`).

Si algo falla, **exit distinto de cero** — no mergear / no deployar hasta arreglar o ampliar el paquete con cuidado.

**Regla del equipo:** si el blindaje falla, se arregla y se deja verde antes de seguir; los fixes entran al manifiesto cuando corresponda para que no vuelva a romper.

## Agregar tests al gate

Editá `scripts/blindaje-tests.txt` (una ruta por línea, relativa a `backend/`). Corré blindaje y actualizá `BASELINE-SNAPSHOT.md` si cambia el conteo esperado.

## Foto baseline

Ver `BASELINE-SNAPSHOT.md` para el estado **antes** del harness y la checklist post-montaje.

## Deploy prod (3-2-1)

Rutina: **push `main` → blindaje verde (CI) → Vercel + Railway**.

- Doc: [DEPLOY-3-2-1.md](./DEPLOY-3-2-1.md)
- Local (portero antes de push): `.\scripts\deploy-321.ps1`
- Emergencia: `.\scripts\deploy-321.ps1 -Deploy` (solo con blindaje OK)

`run-blindaje` no despliega solo; `deploy-321` orquesta blindaje + opcional prod.