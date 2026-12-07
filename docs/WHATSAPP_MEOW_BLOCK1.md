# WhatsApp meow — riesgos y escalabilidad (Bloque 1)

## Riesgos (WhatsApp Web / whatsmeow)

- No es WhatsApp Business Cloud API. Meta puede limitar o suspender números vinculados vía Web.
- whatsmeow depende del protocolo no documentado; puede romperse con actualizaciones de WhatsApp.
- No implementamos evasión de controles ni garantías anti-ban.

## Arquitectura

- **Servicio Go** (`services/nexus-whatsapp`): sesiones whatsmeow, SQLite por sesión bajo `NEXUS_WHATSAPP_DATA_DIR/c{company}/u{user}/{session}/`.
- **Backend Python**: metadata multi-tenant, API usuario, webhook interno, mensajes persistidos.
- **Sin URL Go**: motor **simulate** in-process (tests/dev). Con `NEXUS_WHATSAPP_MEOW_URL` → HTTP al servicio Go.

## Aislamiento

- Toda operación valida `company_id` + `user_id` + `session_uuid`.
- Token interno `NEXUS_WHATSAPP_INTERNAL_TOKEN` en Go ↔ Python.
- Límite opcional: `NEXUS_WHATSAPP_MAX_SESSIONS_PER_USER` (0 = sin tope en código).

## Mediciones (entorno local, simulate)

Ejecutá `pytest tests/test_whatsapp_meow_block1.py -k memory` y `-k scoring_batch`.

- Memoria simulate ~50 sesiones: tracemalloc en test (orden ~KB/sesión en Python; Go requiere `go test` local).
- CPU envío simulado: 100 mensajes &lt; 5 s en test (solo Python+SQLite, sin red).

**No extrapolar** a 200+ sesiones whatsmeow reales sin medir el binario Go con dispositivos conectados.

## Escalar horizontalmente (orientación)

- Particionar sesiones por shard (company o hash session_id).
- Un proceso Go por shard; balanceador con afinidad por sesión.
- Almacenamiento: SQLite por sesión no compartido entre réplicas; backup cifrado de `DATA_DIR`.
- Cola de outbound/inbound entre shards y Nexus API.

## Manual pendiente

- Instalar Go, `go mod tidy`, levantar servicio con `NEXUS_WHATSAPP_SIMULATE=0`.
- Escanear QR real con celular.
- Validar recepción en webhook y envío a contacto de prueba controlado.
