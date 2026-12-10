# Foto producción — 2026-12-07 (pre-deploy paquete local)

Registro **solo lectura** antes de subir blindaje + WIP probado en local. Usar para comparar si algo se rompe post-deploy.

## Git remoto (`origin/main`)

| Campo | Valor |
|--------|--------|
| **SHA** | `f1692b295812b4a859764f141be627b4e36c6531` |
| **Últimos commits** | `f1692b2` fix imports main boots outbound · `dba0292` outbound copy rules en banco |
| **Local antes de merge** | `b91e7da` (behind 2) + WIP grande sin pushear |

## API producción

| Campo | Valor |
|--------|--------|
| **URL** | `https://api-production-21aa.up.railway.app` |
| **Health** (2026-12-07 ~14:45 ART) | `status: ok`, `prod_ready: true`, `real_mode: true`, `demo_seed_disabled: true`, `google_oauth_configured: true`, `sequence_testing_enabled: false` |

## Automatización (mismo momento)

| Señal | Estado |
|--------|--------|
| `scheduler_running` | true |
| `auto_send_enabled` | true |
| `gmail_automation_active` | true |
| `sequence_touches_scheduler` | true |
| `whatsapp_humanize_worker` | alive |
| Campañas en Gmail inbound tick | 8 (ids: 1, 13, 15, 16, 19, 27, 28, 31) |
| Sourcing refill tick | 15 campañas vistas; `imported=0` en ese tick |
| Calendar sync | OK con aviso puntual `invalid_grant` en 1 vendedor / 10 sellers (reconectar Google) |

## Comportamiento acordado “funciona muy bien” en prod

- Outreach real (`NEXUS_REAL_MODE`), sin seed demo ni testing reset.
- Scheduler + toques de secuencia + inbound Gmail activos.
- Outbound copy guards desplegados (`dba0292`).

## Qué **no** está en prod todavía (WIP local)

- Import de cupo por **oleadas de toque** (`auto_bootstrap` / `prospecting_lead`).
- Fix **Borrar campaña** → Base de prospectos + limpieza WA dispatch (validado local).
- Harness **blindaje** (`scripts/run-blindaje.ps1`, CI curated) — se sube en paso 2.
- Meow WhatsApp: servicio Go aparte (local `8091`); prod usa URL Railway en `.env.production.example`.

## Rollback mental

Si post-deploy falla: redeploy Railway al SHA **`f1692b2`** (estado de esta foto). Vercel frontend al commit asociado al mismo deploy.

---

## Post-push (2026-12-07 ~14:55 ART)

| Campo | Valor |
|--------|--------|
| **Pushed** | `main` → `80e7f2e` (GitHub) |
| **Blindaje local post-merge** | **100 passed** + `npm run build` OK |
| **Merge** | `origin/main` (outbound prod) integrado; `prospect_sequence` local restaurado tras conflicto |
| **Deploy Railway/Vercel** | **pendiente** — vos probás; no auto-deploy desde este paso |