# Playbook Support Ops — Cobros, tools y alta

Para **Road to +50** (ítems B3, B2, B5). Rol: **Director / Owner** en Nexus (CostGuard).  
Top-ups reales en cuentas tools: **Joaquín** (Prospeo / OpenAI / Brave).

---

## A. Dos caminos

| Camino | Cuándo | Dónde |
|--------|--------|--------|
| **Piloto / prueba** | Trial (ej. 30 créditos), sin cobro mensual aún | Script `provision_*_trial.py` o `provision_client_workspace.py` — **no** usar cobro mensual |
| **Cliente que paga por Ops** | Renovación mensual o primer mes cobrado | UI **Cobros y créditos** (`OpsBillingPage`; doc histórico: `/ops-cobros`) |

**Piloto:** la empresa puede quedar en trial / créditos ya en wallet (transferencia desde pool CostGuard).  
**No** hace falta «Sí, pagó» en Cobros Ops si **nunca** entraron al ciclo mensual.

**Cliente pago:** siempre el ritual **B3** (abajo), mismo día que arranque Search serio → **B2**.

---

## B3 — Ritual mensual: cobro → tools → acreditar

**Orden fijo** (la UI no deja saltear):

1. **Elegir empresa** en el selector (no operar en CostGuard si estás cobrando a CIE/F1).
2. **Plan** — Starter / Scaler / Custom y cupo si es custom.  
   - Solo antes de marcar pago.  
   - Ver **Precio cliente**, **COGS tools**, **Cupo** (créditos Nexus del mes).
3. **Sí, pagó** — confirma cobro del ciclo `YYYY-MM`.  
   - Sin esto: no se pueden marcar tools ni acreditar.
4. **Tools (Joaquín fuera de Nexus)** — en Prospeo / OpenAI / Brave, cargar los **USD sugeridos** que muestra Nexus para ese plan.  
   - Volver a Nexus y marcar cada tool **top-up hecho** (OpenAI, Prospeo, Brave).  
   - Si el monto sugerido es **0**, el paso queda auto-OK.
5. **Acreditar créditos Nexus** — una vez por ciclo.  
   - El cliente debe ver el pool en **Créditos**.  
   - Si el wallet ya tenía cupo del mes (seed), Nexus puede registrar **0** extra sin duplicar.

**Errores típicos**

| Mensaje | Qué hacer |
|---------|-----------|
| Primero marcá que el cliente pagó | Paso 3 |
| Completá top-up OpenAI / Prospeo / Brave | Paso 4 (Joaquín + ticks en UI) |
| Ya se acreditaron créditos este ciclo | No repetir; es otro mes (`cycle_key`) |

**Stripe / MP:** renovación automática de créditos vía billing; este ritual es para **`billing_provider=ops`**.

Referencias: `docs/BILLING.md`, alta empresa `docs/OPS-ALTA-CLIENTE.md`.

---

## B2 — Tools el mismo día que el primer Search serio

**Regla:** no le digas al cliente «Explorá mañana» si hoy no hay cupo tools.

Checklist **mismo día** (ideal: **antes** de la primera llamada post-alta):

- [ ] Créditos Nexus visibles para el owner/SDR (`/creditos`).
- [ ] **Prospeo** con saldo suficiente para el plan (CostGuard ~150 contactos triple canal como referencia operativa).
- [ ] **OpenAI** con saldo (redacción + inbound).
- [ ] **Brave** si el plan/ICP usa búsqueda web en Search.
- [ ] Cliente con **mail o M365** conectado si van a secuencia email (ver onboarding C1).

Si el alta es **piloto**: el script ya movió créditos Nexus; igual verificar **Prospeo/OpenAI** antes del primer Search (transferencia de créditos ≠ recarga Prospeo).

---

## B5 — Antes de sumar cliente N (cupo tools)

Revisar **una vez por alta**, no solo por ciclo mensual:

| Check | Acción |
|-------|--------|
| Saldo **Prospeo** (cuenta CostGuard) | ¿Alcanza para ~12 créditos Prospeo × contactos del plan del nuevo cliente? Si no → **Joaquín recarga antes** del alta. |
| **OpenAI** | ¿Cupo API suficiente para el mes agregado? |
| **Brave** | Si aplica Search con web |
| Pool **Nexus** CostGuard | Si el trial sale de transferencia interna, ver saldo idle del owner pool |

**COGS de referencia:** `GET /health/cogs-metrics` (ops).

**No abrir** Search masivo en el cliente hasta B2 en verde.

---

## Quién hace qué

| Tarea | Quién |
|-------|--------|
| Alta workspace, plan, «Sí pagó», acreditar Nexus | Support / MJ (Owner Nexus) |
| Cargar Prospeo / OpenAI / Brave | Joaquín |
| Conectar Outlook/Gmail en Integraciones | Cliente (con guía C1) |
| Probar 1 Search + 1 inbound | Cliente + Support en kickoff |

---

_Actualizado: 2026-12-21 · Cierra Road B3, B2, B5 (documentación)._