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

## Agregar tests al gate

Editá `scripts/blindaje-tests.txt` (una ruta por línea, relativa a `backend/`). Corré blindaje y actualizá `BASELINE-SNAPSHOT.md` si cambia el conteo esperado.

## Foto baseline

Ver `BASELINE-SNAPSHOT.md` para el estado **antes** del harness y la checklist post-montaje.

## Prod

No hay deploy automático desde este script. Railway/prod solo cuando el equipo lo pida explícitamente.