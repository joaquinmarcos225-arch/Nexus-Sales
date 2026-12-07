# Roadmap SaaS (~10 empresas, sales-led)

Lista actualizada 2026-08-14. Reunión → pago → alta Ops. Sin registro público self-serve.

| # | Qué | Quién | Estado |
|---|-----|--------|--------|
| **1** | **Deploy** — HTTPS (Vercel Sales+Support + Railway API) | Hecho | **Hecho** — nexus / support / api |
| **2** | **Cobro** — factura + Ops (sin checkout tipo ChatGPT) | Lo definís vos | Pendiente definición |
| **3** | **Kickoff 10 min** — Google, extensión, 1ª campaña | `docs/KICKOFF_CLIENTE.md` | Hecho |
| **4** | **Nexus Support** — app aparte; en Sales solo **Soporte** | Deploy en support.costguard.com.ar | Hecho |
| **5** | **CRM** — sync automático (sin UI en Configuración) | Ops/server | Hecho (UI sacada; OAuth por cliente si hace falta) |
| **6** | **Validar** WA + timeout 3 días en 1 campaña real | Juntos en prod | Pendiente |

## Hecho esta semana (no rehacer)

Deploy cloud · dedup prospectos entre vendedores de la misma empresa · extensión en Configuración · olvidé contraseña · CRM fuera de la UI · timeout 3d LI/WA · WhatsApp usable en sourcing · alta Ops · Go-live limpio · Soporte + PWA · observabilidad interna en Support (providers, costos, límites, jobs y errores).

## Siguiente (orden)

| # | Qué | Notas |
|---|-----|--------|
| **A** | Google OAuth público (no testers) | In production + `/inicio` y `/privacidad` online. Falta: branding con homepage `/inicio` + video YouTube + submit scopes (`docs/GOOGLE_OAUTH_VERIFICATION.md`) |
| **B** | Extensión Chrome instalación 1 clic | Hecho — Store unlisted + botón Integraciones |
| **C** | SMTP “olvidé contraseña” | `NEXUS_SMTP_*` en Railway para que el código llegue al mail |
| **D** | Cuentas de vendedores | Cuando pases emails (y contraseñas temporales o que elijan vía reset) |
| **E** | Validar campaña real | Email + LI + WA + timeout 3d |
| **F** | Cobro | Definís modelo; yo lo dejo operable en Ops |
| **G** | HubSpot CostGuard ↔ Nexus | Conectar el HubSpot **nuestro** (CostGuard como empresa que usa HubSpot + Nexus); sync automático server-side |

## Elegidas para hacer (2026-10-04)

1. Mejorar filtros y resultados del buscador.
2. Mostrar verificado / no verificado en cada contacto.
3. Cascada de proveedores de datos (C1).
4. Señales de intención por prospecto (C6) — definir en base a qué.
5. Analizar devolución de créditos (C2): el crédito no depende de un solo canal; ver si conviene.
6. Buscador: verificados primero; no verificados en las últimas páginas.
7. Transcribir y entender audios de WhatsApp.
8. Derivaciones: si responden "hablá con X", pedir el contacto y escribirle.
9. "Más adelante": el día indicado, sumarlo a una campaña de follow-up predeterminada, con el contexto anterior.
10. IA que aprende qué mensajes y estructuras funcionan por canal y los usa con los de mayor fit.
11. Agendar desde la respuesta, todas las formas: ofrecer 2-3 horarios, chequear el horario que propone el prospecto, confirmar o pedir el mail para la invitación.

## Copiar de la competencia (agendado 2026-10-04, después de Meta)

Detalle por competidor: `docs/competencia/Competencia-Nexus.pdf` (editable: `.docx` o `generar_competencia.py`).

| # | Qué | De quién | Notas |
|---|-----|----------|-------|
| **C1** | Cascada de datos: si Prospeo no trae mail/teléfono, probar un 2º proveedor | Clay | Cobrar crédito solo si se encontró el dato |
| **C2** | Garantía: si el mail rebota, se devuelve el crédito | UpLead | Automático al detectar bounce |
| **C3** | Secuencias con condiciones (si no abre el mail → WhatsApp; si respondió → frenar) | Reply.io / Clientify | Por canal y por evento |
| **C4** | Precios publicados, prueba sin demo, "usuarios ilimitados" explícito en los planes | Instantly / AiSDR / HeyReach | Ya no limitamos usuarios: falta decirlo |
| **C5** | Estratega IA: describís a tu cliente ideal y arma la campaña completa | AiSDR | Filtros + mensajes + canales + cadencia |
| **C6** | Señales de intención (empresas contratando vendedores, ronda de inversión, etc.) | ZoomInfo / Cognism | Priorizar prospectos "calientes" |
| **C7** | Bandeja única de respuestas (email + WhatsApp + LinkedIn) con borrador IA | Instantly (Unibox) / Respond.io / LGM | Clasificar: interesado / más adelante / no |
| **C8** | Mostrar "verificado / no verificado" en cada contacto | Apollo (lo que le falta) | Confianza del cliente |
| **C9** | Tablero del vendedor: qué hacer hoy, en orden | Salesloft | Ya existe parcial (bandeja LinkedIn) |
| **C10** | Mensaje de venta: "en LatAm los decisores están en WhatsApp" + calificación SPIN | Lymera | Landing + guiones de la IA |

**Evitar:** mensajes genéricos en masa (Artisan), contactos sin verificar, contratos anuales y extras ocultos, automatizar LinkedIn de forma riesgosa.

## Deuda observabilidad Support (guardar — 2026-08-14)

v1 del panel **Operaciones** está hecha y en prod. Pendiente / a medias:

1. **Costos = estimados**, no consumo real de OpenAI / Prospeo / Brave.
2. **No hay snapshot por empresa** (`/support/ops/companies/{id}/…`) — solo vista global.
3. **`/billing-ops/board`** sigue sin gate estricto de Support ops (queda de antes).
4. **Prospeo “sin lectura reciente”** hasta pulsar actualizar saldo.
5. **Dev local** Vite a veces cae o salta a 5175 si 5174 está ocupado; prod es lo estable.
6. **Fuera de este trabajo (lista grande):** SMTP · HubSpot CostGuard · campaña real · calidad ICP.
