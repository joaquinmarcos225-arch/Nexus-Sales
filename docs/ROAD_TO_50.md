# Road to +50

Nombre del programa: **Road to +50** — dejar Nexus listo para 50 o más clientes serios (campañas + Search + conversaciones), con planes de créditos amoldados y Support manual al inicio.

Objetivo: volumen sales-led sin romper cupo tools ni inbound.

Criterio de “listo para volumen”: un cliente nuevo puede Search → importar → secuencia → inbound sin romper plata ni quedar en silencio raro; Ops puede cobrar/cargar tools el mismo día.

Pruebas manuales P0: ver `docs/LOCAL_P0_TEST_CHECKLIST.md`.

---

## Fase A — P0 producto (núcleo que no puede fallar)

| # | Ítem | Estado | Notas |
|---|------|--------|--------|
| A1 | Explorar / créditos (`source_person_id`, verification) | **Hecho en local** | Falta: tu prueba checklist §1 → deploy a prod si OK |
| A2 | WhatsApp Meow send / auto-reply (secuencia iniciada, idempotencia) | **Hecho en local** | Falta: checklist §2 → deploy |
| A3 | Gmail inbound + cuota (solo hilo Nexus; defer sin 500) | **Hecho en local** | Falta: checklist §3 → deploy |
| A4 | Operational safety (global stop en toques scheduled; undo kickoff Gmail) | **Hecho en local** | Falta: checklist §4 → deploy |
| A5 | Cerebro inbound (porfavor / “en reunión” / confirm post-agenda / no pitch post-reunión) | **Hecho en local** (ola anterior) | Falta: re-probar en checklist “Antes” → deploy si no está en Railway |
| A6 | Validación humana P0 en local | **Pendiente vos** | `LOCAL_P0_TEST_CHECKLIST.md` |
| A7 | Deploy P0 a prod (solo lo validado) | **Pendiente** | No subir tandas sin tu OK |

**Salida de Fase A:** checklist P0 OK en local + mismos fixes en prod.

---

## Fase B — Cupo y plata (para que 50 no se queden sin Search)

| # | Ítem | Estado | Notas |
|---|------|--------|--------|
| B1 | Planes Nexus personalizados = créditos que el cliente va a usar | **En curso / vos** | Ya acordado: no Starter único para todos |
| B2 | Regla onboarding: **tools cargados el mismo día** que el cliente arranca Search | **Hecho (doc)** | `docs/OPS-SUPPORT-PLAYBOOK.md` § B2 |
| B3 | Playbook Support: cobro → mark paid → tools → acreditar | **Hecho (doc / interno)** | `docs/OPS-SUPPORT-PLAYBOOK.md` § B3 — sin UI en app cliente |
| B4 | Alerta / visibilidad cuando cupo Prospeo o créditos Nexus se acaban | **Hecho (front)** | Banner créditos + notif; Prospeo en Explorar |
| B5 | Recarga Prospeo (y OpenAI) **antes** de sumar el cliente N si el saldo tools no da | **Hecho (doc)** | `docs/OPS-SUPPORT-PLAYBOOK.md` § B5 |

**Salida de Fase B:** cada alta tiene plan + tools + créditos Nexus cerrados el día 1.

---

## Fase C — Onboarding y Support (volumen humano)

| # | Ítem | Estado | Notas |
|---|------|--------|--------|
| C1 | Checklist onboarding cliente (Gmail, calendario si usan, canales, ICP, primer Search) | **Hecho (UI cliente)** | Soporte → «Prospectá en ~10 min» · `docs/ONBOARDING-CLIENTE.md` |
| C2 | Support carga créditos / tools a mano | **OK por ahora** | Revisar cuando tickets > capacidad |
| C3 | Runbook: Gmail invalid_grant, secuencia no inicia, WA no contesta, Search vacío | **Hecho** | `/soporte/problemas` + `docs/RUNBOOK-SOPORTE-COMUN.md` |
| C4 | Multi-tenant: no mezclar datos entre empresas (seguir vigilando) | **Base hecha**; no aflojar | Cualquier bug acá es P0 inmediato |

**Salida de Fase C:** Support puede dar de alta y sostener sin preguntarle al dev cada vez.

---

## Fase D — Estabilización producto (después del P0, de a poco)

No bloquea el primer tramo de altas; sí evita que 50 multipliquen rarezas.

| # | Ítem | Estado | Notas |
|---|------|--------|--------|
| D1 | Bajar fallos de suite que toquen campaña / Search / inbound / billing | **En curso** | 99 → 92; seguir priorizando impacto cliente |
| D2 | Resto de ~90 rojos (copy, edge Meow Go, postergados, etc.) | **Deuda** | Solo si rompen demo o ticket real |
| D3 | LinkedIn: mantener LI-SAFE (asistido); no reactivar probes | **Frozen OK** | Volumen ≠ automatizar LI a lo loco |
| D4 | Meow a escala (muchas sesiones / números) | **Más adelante** | Infra cuando haya demanda real de WA nativo masivo |

**Salida de Fase D:** menos tickets raros por cliente; suite más limpia en lo que importa.

---

## Fase E — Crecimiento controlado a 50+

| # | Ítem | Estado | Notas |
|---|------|--------|--------|
| E1 | Primeros clientes piloto (pocos, bien acompañados) | **Pendiente / en paralelo** | Validar A+B en prod con gente real |
| E2 | Ritmo de altas: N por semana según cupo tools + horas Support | **Pendiente** | No abrir 50 el mismo día |
| E3 | Revisar COGS real (`/health/cogs-metrics`) vs lo cobrado | **Pendiente** | Ajustar planes si un vertical quema de más |
| E4 | Cuando Support no dé abasto → automatizar lo repetido (avisos cupo, onboarding) | **Futuro** | No antes de tiempo |

**Salida de Fase E:** 50+ activos sin apagar Search ni ahogar Ops.

---

## Orden recomendado (corto plazo)

1. **Vos:** checklist P0 local (`LOCAL_P0_TEST_CHECKLIST.md`).
2. **Deploy** de lo validado a prod.
3. **Cerrar proceso** B2–B3 + C1 (una página onboarding + “tools el día 1”).
4. **Altas** de a poco; amoldar Prospeo/OpenAI por cliente.
5. **Seguir** P0/P1 de producto solo lo que rompa campaña/Search/inbound (D1).

---

## Resumen rápido

| Bloque | ¿Listo para volumen? |
|--------|----------------------|
| P0 código local | Casi — falta tu prueba + deploy |
| Cupo / planes tools | Modelo OK — falta ritual por alta |
| Support manual | OK a corto plazo |
| Suite / edge cases | No hace falta 0 fallos para llegar a 50; sí ir bajando lo crítico |
| 50+ el mismo día sin proceso | No — altas escalonadas + tools cargados |
