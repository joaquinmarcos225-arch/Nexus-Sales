# Plan: llenar cupo de campaña por canal del plan de secuencia

**Estado:** borrador para revisión (sin implementar hasta OK explícito).  
**Contexto:** casos como Test 22 — pipeline “listos para importar” pero **0 importados** porque el día 1 es email y los leads vienen sin mail, aunque tengan otro canal en toques posteriores.

---

## Objetivo

Al buscar prospectos para una campaña con cupo **N**:

1. Importar hasta **N** personas que puedan ejecutar **algún toque** del plan de secuencia (en orden de preferencia).
2. **Prioridad 1:** canal del **primer toque** (día más bajo del plan).
3. **Prioridad 2:** si aún falta cupo, canal del **segundo toque** que tenga canal definido.
4. **Prioridad 3:** si aún falta, **tercer toque** (y seguir en orden del playbook hasta recorrer todos los toques con canal).
5. Mantener reglas actuales de **ICP**, duplicados en tenant, HQ/geo cuando aplique, y créditos.

**No objetivo:** importar gente **sin ningún canal** del plan solo para “rellenar número” en automático (ver sección Final).

---

## Comportamiento hoy (resumen)

- El pipeline puede dejar personas en “listos para importar”.
- `_importable_external_ids` solo acepta quien cumple **el primer toque** (ej. email corporativo si D1 = email).
- Resultado: cupo **0/N** o **menor que N** aunque haya candidatos con LinkedIn/WhatsApp para días siguientes → stall “sin matches”.

---

## Comportamiento deseado

### 1. Orden de toques

- Leer el **plan de secuencia** de la campaña (steps con `day` + `channel`, o mapa de plantilla fija).
- Ordenar toques por **día ascendente**; ignorar toques sin canal.
- Normalizar canales: `wa` / `phone` → `whatsapp`.

### 2. Oleadas de import (misma corrida de bootstrap)

Para cada slot libre del cupo (hasta `remaining_slots`):

| Oleada | Quién entra |
|--------|-------------|
| A | Candidatos que cumplen **toque 1** (ICP + canal D1 + no duplicado + gates actuales) |
| B | Si falta cupo: candidatos que **no** entraron en A y cumplen **toque 2** |
| C | Si falta cupo: igual para **toque 3**, luego 4, … hasta agotar toques del plan |
| — | No importar en automático a quien **no** tenga canal en **ningún** toque del plan |

Dentro de cada oleada, mantener el **ranking ICP** actual (mail+celular verificados, score, etc.).

### 3. Arranque de secuencia (kickoff)

- Guardar en el prospecto (o derivar al kickoff) **el primer toque ejecutable** según el oleada en que entró (ej. entró por oleada B → no intentar email D1; arrancar en el día/canal que justificó el import).
- Si la campaña **no** está `running` o autopilot pausado: solo importar; kickoff como hoy (no forzar).
- Si está `running`: el motor debe **saltar** toques imposibles por dato hasta el primer toque válido (sin inventar mail).

### 4. UI y mensajes de sourcing

- Dejar de mostrar solo “sin matches” cuando hay gente en pipeline pero 0 importables por D1.
- Mensaje ejemplo: *“0 con email (día 1); importamos 1 con LinkedIn (día 4). Faltan 0 para el cupo.”*
- Stall (`paused_stall`): solo si **varias** vueltas sin importar **ni** en oleada A **ni** B **ni** C… (nadie con canal en ningún toque), o pool/ICP realmente vacío.

### 5. Lo que no cambia

- Créditos, reserva de campaña, tenant isolation, HQ Argentina, Explorar/reveal, insert manual.
- Contenedores fijos (Base, Postergados, Secuencias individuales).
- Reglas de copy outbound (presentación, D1, etc.) — solo cambia **quién** entra y **desde qué toque** arranca.

---

## Si después de todas las oleadas sigue faltando cupo

**Política acordada (sin “relleno ciego”):**

- **No** importar automáticamente perfiles sin canal en **ningún** toque del plan.
- Opciones operativas (producto actual): Explorar, manual, aflojar ICP, otro canal en D1, esperar reintento.
- *Futuro opcional (fuera de este plan):* tier “solo ICP, sin canal” con badge **“faltan canales”** y **sin** kickoff hasta enrich — solo si lo piden explícito en otra iteración.

---

## Archivos / áreas probables (implementación)

| Área | Rol |
|------|-----|
| `prospecting_lead.py` | Helpers: canal por toque, `lead_has_channel_for_touch(lead, touch)` |
| `auto_bootstrap.py` | `_importable_external_ids` → oleadas por toque; orden de import |
| `prospect_sequence.py` / kickoff day1 assisted | Primer toque ejecutable si entró por fallback |
| `sourcing_efficiency.py` | Mensajes y criterio de stall (0 import en todas las oleadas) |
| Tests nuevos + `test_campaign_delete` ya en blindaje | Caso email D1 vacío + LI día N |

---

## Pruebas antes de prod

1. `.\scripts\run-blindaje.ps1` — debe seguir en verde.
2. **Test 22-like:** cupo 1, D1 email, pipeline con 10 sin mail pero con LI en día posterior → **1/1** importado, kickoff en LI (no mail D1).
3. **Cupo grande:** 45 con mail + 5 solo LI → **50/50** si hay 5 con LI en algún toque.
4. **Nadie con ningún canal:** sigue stall o mensaje claro; **no** import 0 útiles fingidos.
5. Manual en local: campaña borrador vs running.

**Deploy:** solo cuando el equipo lo pida; no Railway hasta OK.

---

## Riesgos y mitigación

| Riesgo | Mitigación |
|--------|------------|
| Secuencia intenta mail sin mail | Kickoff atado al toque de import |
| Calidad baja en oleada C | Mismo `fit_threshold` / ICP gate en todas las oleadas |
| Plan IA sin steps claros | Fallback a `allowed_channels` ordenados como hoy + documentar límite |
| Más complejidad en logs | Diagnóstico en meta: `import_tier: day_1_email` / `day_4_linkedin` |

---

## Checklist para arrancar (cuando digas “sí”)

- [ ] OK de este documento (o ajustes marcados).
- [ ] Implementar oleadas A→B→C en import.
- [ ] Ajustar kickoff / primer toque ejecutable.
- [ ] Mensajes UI sourcing.
- [ ] Tests + blindaje.
- [ ] Probar Test 22 o clon en local.
- [ ] Deploy prod solo con tu OK.

---

## Preguntas abiertas (respondé al leer)

1. ¿Plantillas **solo un canal** en todo el plan (solo mail)? → oleadas B/C vacías; comportamiento = hoy, OK.
2. ¿Campaña multicanal mismo día (D1 mail y WA)? → oleada A exige **ambos** o **al menos uno** del día 1 — recomiendo **al menos el canal del step** (un step = un canal).
3. ¿Import manual / Explorar sigue igual? → sí, fuera de este plan.