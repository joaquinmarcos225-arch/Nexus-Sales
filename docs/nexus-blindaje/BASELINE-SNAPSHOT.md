# Foto baseline (antes del blindaje harness)

Registro para comparar **después** de agregar scripts/gate: el comportamiento del producto no debería cambiar; solo sumamos el portero.

| Campo | Valor |
|--------|--------|
| **Fecha** | 2026-12-07 (local) |
| **Git HEAD** | `b91e7daf68f98d4f6aa4bafc5f3a801b471e5d84` |
| **Rama** | `main` (behind origin 2 commits) |
| **Working tree** | sucio — ~111 archivos con cambios locales (WIP previo al blindaje) |

## Checks manuales (pre-harness)

| Check | Resultado |
|--------|-----------|
| `from app.main import app` | OK — `Nexus Sales API` |
| Pytest paquete blindaje (10 archivos, ver `scripts/blindaje-tests.txt`) | **88 passed** (~15 s) |
| `test_campaign_delete_preserves_prospects` | **no** incluido en gate (falla hoy; fix aparte) |
| `frontend/npm run build` | OK |
| Suite pytest **completa** | muchos fallos (baseline `_baseline_pytest.txt`); no usamos eso como gate |

## Alcance del blindaje acordado

- Curated tests: HQ Argentina, multi-tenant, billing/créditos ops, mailbox, límites envío.
- Import smoke del backend.
- Build de producción del frontend.
- **No** deploy a prod hasta aviso explícito.
- Fix «Borrar campaña» **después** de validar este baseline.

## Verificación post-blindaje

Tras montar `scripts/run-blindaje.ps1` (mismo día):

- [x] WIP intacto; sumados solo harness: `scripts/blindaje-tests.txt`, `scripts/run-blindaje.ps1`, `scripts/run-blindaje.sh`, `docs/nexus-blindaje/*`, `.github/workflows/ci.yml` (CI usa el mismo manifiesto; **no** pusheado a remoto)
- [x] `.\scripts\run-blindaje.ps1` → **exit 0**
- [x] Paquete pytest: **88 passed** (igual que pre-harness)
- [x] `npm run build` → OK

**Post-blindaje:** 2026-12-07 09:46 ART — `Blindaje OK.` Sin cambios en `backend/app` ni `frontend/src` por esa tarea.

## Fix «Borrar campaña» (local, sin deploy)

- Contactos → **Base de prospectos** (secuencia en pausa); campaña eliminada del listado.
- `WhatsAppDispatch` ya no bloquea el DELETE (409).
- Gate: `tests/test_campaign_delete_preserves_prospects.py` en blindaje (**90 passed** tras el fix).