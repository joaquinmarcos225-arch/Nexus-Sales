# CIE — antes de entregar la cuenta a `sviveros@cie.com.mx`

**Empresa en Nexus:** CIE  
**Owner / prueba:** sviveros@cie.com.mx  
**Créditos trial:** 30 (transferidos desde Joaquín prod al crear la cuenta)

## Pendiente (no entregar login hasta esto)

- [ ] **Nombre y apellido reales** del tester → actualizar en Nexus (**Mi perfil** o soporte) y en contacto de billing.
- [ ] **Microsoft 365 (recomendado CIE / Outlook):** en Nexus → **Integraciones** → **Conectar Microsoft 365** con el usuario que operará campañas (correo + agenda en un solo consentimiento). Si IT de CIE pide aprobación, usar el mismo flujo admin consent que en tenant CostGuard.
- [ ] **Google OAuth testers** (solo si usan Gmail además de Outlook): agregar `sviveros@cie.com.mx` en [Google Cloud Console](https://console.cloud.google.com/) → proyecto Nexus → **OAuth consent screen** → **Test users**. Sin esto: error 403 al conectar Gmail/Calendar.
- [ ] **Producto** patrocinio F1 (nombre corto + ficha) cargado en la empresa CIE.
- [ ] Verificar login: chip/barra muestra **CIE**, no CostGuard.
- [ ] Extensión LinkedIn en el **PC del cliente**, cuenta LI del SDR.

## Microsoft 365 — qué queda automatizado (dic 2026)

Con Outlook + Calendar conectados en prod:

- Secuencia **email** sale por Outlook si no hay Gmail usable (caso típico CIE).
- **Inbound** al buzón conectado: Nexus lee, responde y **agenda reuniones** (huecos reales, invite en Calendar).
- No hace falta Google para operar mail + agenda si todo el equipo es `@cie.com.mx` / M365.

Smoke post-conexión (15 min): enviar mail de prueba a un Gmail personal → responder con horario → confirmar invite en Outlook.

## Post-alta técnica (Nexus)

- [ ] Empresa + usuario creados (script `provision_cie_trial.py` o Support ops).
- [ ] 30 créditos visibles en CIE; Joaquín prod −30.
- [ ] Contraseña inicial entregada por canal seguro; el usuario puede cambiarla después.

## Regla operativa

El SDR entra **solo** con su usuario; no usar el Chrome de CostGuard para operar campañas CIE.

Última actualización: 2026-12-14