# Pruebas pendientes (arreglos ya subidos)

Lista de todo lo que se fue arreglando, para probarlo junto al final.
Marcar con [x] cuando esté probado.

## 1. Reglas en uso + reveals gratis globales
- [ ] Las reglas activas se aplican al generar mensajes.
- [ ] Los reveals gratis se cuentan a nivel global (no por campaña).

## 2. Área Mail = lo mismo que "Actividad de Nexus" (mail)
- [x] Lo que Nexus hace por mail en la actividad aparece también en la pestaña Mail. *(wired MailSentQueue 13/11)*
- [x] Cards: "Mail enviado a" (naranja), "Te respondió" (celeste), "Respondimos a" (verde). *(wired 13/11)*
- [x] Tocar una card despliega asunto + cuerpo y el link "Abrir en Gmail". *(wired 13/11)*

## 3. WhatsApp: no tomar mensajes viejos (extensión de Chrome Web Store 0.20.2, con Nexus de internet)
- [ ] Un mensaje viejo del prospecto (anterior a nuestro envío) NO se toma como respuesta.
- [ ] Una respuesta nueva después de nuestro mensaje SÍ se detecta.
- [ ] Una respuesta pasadas las 48 h igual entra como inbound.
- Nota: la 0.20.2 de la tienda sí lee respuestas (solo las posteriores al primer contacto). La 0.18.75 es solo para Nexus corriendo en la compu.

## 4. Topes diarios por vendedor
- [ ] Gmail: 400 mails en 24 h.
- [ ] LinkedIn: 80 por día y 100 invitaciones por semana.
- [ ] WhatsApp: 200 por día (+1 por cada respuesta recibida hoy) y 150 por mes a gente que no respondió.
- [ ] Al llegar al tope aparece el aviso de límite y se retoma cuando se libera cupo.

## 5. Cuidado de la casilla de Gmail
- [x] Arranque gradual: casilla nueva arranca en 20/día y sube 20 por día hasta 400. *(código + tests mailbox_health 13/11)*
- [x] Casilla que ya venía mandando no arranca de cero. *(código + tests 13/11)*
- [x] Los mails automáticos salen espaciados (no todos juntos); el envío manual no espera. *(código + tests 13/11)*
- [x] Un mail que rebota: aviso en la actividad y no se le vuelve a mandar a esa dirección (el paso de mail se saltea). *(código + tests 13/11)*
- [x] Muchos rebotes en el día → baja el tope a la mitad y avisa; se recupera después de 2 días buenos. *(código + tests 13/11)*
- [x] Al conectar Gmail con dominio propio se revisa SPF/DKIM/DMARC; si falta algo, aviso con pasos. *(código 13/11; card visible en Mail)*
- [x] Pestaña Mail: tarjeta con estado de la casilla (sana / en arranque / envío reducido) y "Cómo arreglarlo". *(MailboxHealthCard wired vía MailSentQueue 13/11)*

## 6. Fugas de créditos
- [ ] Campaña normal: un prospecto al que le faltaba un dato (se buscó en segundo plano) NO descuenta un crédito extra al arrancar.
- [x] Vendedor sin créditos asignados: no puede agrandar una campaña ni agregar prospectos (aparece "no hay créditos asignados"). *(prueba automática 14/10)*
- [x] El director de un cliente no puede hacer carga manual de créditos (solo el equipo de Nexus). *(prueba automática 14/10)*
- [ ] Borrar o mover prospectos ya trabajados no devuelve su crédito al borrar/achicar la campaña, ni libera su lugar.
- [x] Secuencia individual: descuenta 1 solo crédito por persona. *(probado 14/10: 139 → 138)*
- [x] Cambiar el vendedor de una campaña (o desvincular a un vendedor): los lugares sin llenar pasan al nuevo vendedor sin cobrar de nuevo; los créditos libres del director no cambian. *(prueba automática 14/10)*
- [x] Doble clic en crear campaña / arrancar secuencia no descuenta de más. *(prueba automática 14/10, crear campaña)*
- [ ] Explorar → "Agregar a campaña" que falla (ej. sin créditos): el contacto NO queda revelado gratis.
- [ ] Secuencia individual que no puede mandar nada: muestra "No se descontó el crédito" y el prospecto queda sin arrancar para reintentar.

## 7. Planes y cobros (solo equipo Nexus)
- [ ] Caja de créditos: ya no existe "Acreditación del plan" para nadie (ni para Nexus). Los créditos solo se activan desde Support (cobro → proveedores → activar). *(servidor verificado 14/10; falta mirar la pantalla)*
- [x] Un cliente no puede cambiarse el plan ni activar un plan sin pagar (aunque lo intente por fuera de la pantalla). *(prueba automática 14/10)*
- [ ] Renovación: los créditos del mes nuevo entran recién cuando Nexus marca el pago en Cobros.

## 8. Gmail desconectado
- [x] Quitar el acceso de Nexus desde la cuenta de Google del vendedor (myaccount.google.com → Seguridad → Apps con acceso): en menos de 15 min llega un mail "Tu Gmail se desconectó de Nexus" (y notificación si las tiene activadas). *(backend note_gmail_down + tests; QA manual de revocar opcional)*
- [x] En la pestaña Mail de la campaña aparece el cartel rojo "Tu Gmail se desconectó" con link a Integraciones. *(MailboxHealthCard wired 13/11)*
- [x] No llega un mail repetido cada 15 min: solo un recordatorio por día mientras siga desconectado. *(GMAIL_ALERT_REPEAT 24h + test)*
- [x] Al reconectar Google: el cartel desaparece, la actividad dice "Gmail reconectado" y los mails siguen solos. *(note_gmail_back + test)*
- [x] Mientras está desconectado, arriba de todas las pantallas de Nexus aparece la franja roja "Tu Gmail se desconectó" con botón "Reconectar". Desaparece al reconectar. *(tone error/rose 13/11)*

## 9. Respuestas en campañas pausadas
- [x] Pausar una campaña y responder (desde otra casilla) a un mail de esa campaña: en menos de unos minutos la respuesta aparece en Nexus. *(listening campaigns + test_paused_campaign_replies)*
- [x] La respuesta NO se manda sola: queda como borrador para revisar, y la actividad dice "Campaña pausada: la respuesta ... quedó como borrador". *(inbound_auto_reply campaign_paused → draft)*
- [x] Una respuesta que ya estaba programada para salir cuando se pausó: también queda como borrador (no se pierde). *(still_auto respeta automation_paused)*

## 10. Fuera de la oficina
- [x] Responder a un mail de Nexus con una respuesta automática "Estoy fuera de la oficina hasta el [fecha]": la secuencia de esa persona NO se frena, Nexus no le contesta, y la actividad dice "está fuera de la oficina y vuelve el [día siguiente]. ... el próximo toque sale el ...". *(out_of_office + tests)*
- [x] El próximo toque de esa persona sale ese día (si cae fin de semana, el lunes) y los siguientes mantienen el mismo espaciado. *(apply_out_of_office / compute_next_touch)*
- [x] Respuesta automática sin fecha ("estoy de vacaciones"): la secuencia sigue normal y queda anotado en la actividad. *(tests out_of_office)*
- [x] Ese mensaje automático no aparece en "Responder" ni cuenta como respuesta en las métricas. *(direction auto_reply; metrics filtran inbound)*

## 11. Support · Empresas y pagos
> Reemplazada por las secciones 13, 15 y 17 (Support cambió). No hace falta probarla.
- [ ] En Nexus Support, menú "Empresas y pagos": arriba "Para hacer", después "Pagos de Nexus" y abajo los cuadraditos de cada empresa.
- [ ] Pagos de Nexus: cargar monto y fecha de Railway (y los demás). 7 días antes aparece en "Para hacer"; al tocar "Pagado" pasa solo al mes siguiente.
- [ ] Empresa con día de cobro dentro de 5 días: aparece "Cobrarle el plan…". "Ya pagó" → aparecen "Cargar OpenAI / Prospeo / Brave para esta empresa" con montos. "Ya lo cargué" en los tres → "Acreditarle N créditos". "Acreditar" → la empresa recibe los créditos y desaparece de la lista.
- [ ] Tocar un cuadradito abre la ficha: cobro del mes, día de cobro, contacto, notas (se guardan), equipo con estado de Gmail, créditos, campañas e historial de meses.
- [ ] Un director de una empresa cliente NO puede marcarse como pagado ni acreditarse créditos (antes podía).

## 12. Entrar a Nexus Support
- [x] Joaquín (joaquin@costguard.com.ar) entra a support.costguard.com.ar con su contraseña nueva (es la misma para Sales). *(probado 14/10)*
- [x] El login de Support ya no da error (antes fallaba para todos). *(probado 14/10)*
- [ ] Campaña con LinkedIn sin conexión: el toque de LinkedIn se saltea y la secuencia sigue (antes podía trabarse).
- [ ] Último mensaje de despedida de los follow-ups sale sin error.

## 13. Support más simple y ordenado
- [ ] Empresas y pagos: tres bloques plegables (flechita). "Para hacer con clientes" muestra solo cobros / cargas / acreditar de clientes (ya no los pagos de Nexus).
- [ ] "Pagos de Nexus" es un solo bloque con la tabla editable y una columna Estado (Al día / Falta fecha / Hoy / Vencido). El número de arriba avisa cuántos hay por pagar o sin fecha.
- [ ] Al recargar la página, cada bloque queda abierto o cerrado como lo dejaste.
- [ ] Operaciones: arriba un cartel verde "Todo funcionando bien" o rojo con la lista de lo que hay que mirar. Debajo 4 números. El resto (créditos que podemos dar, gasto por proveedor, envíos por canal, errores, procesos automáticos) en plegables cerrados.
- [ ] Sin palabras técnicas: nada de Headroom, COGS, Scheduler, Jobs, seq, Top-up.

## 14. Eliminar cuentas desde Support
- [ ] Empresas y pagos → abrir empresa → Equipo → "Eliminar" en una cuenta de prueba (ej. SDR test). Pide confirmación.
- [x] Después: la cuenta desaparece de Support y del Equipo en Nexus Sales; ya no puede entrar (si estaba logueada, la saca). *(prueba automática 14/10)*
- [x] Sus prospectos y campañas aparecen a nombre del director; sus créditos sin usar vuelven a la empresa. *(prueba automática 14/10)*
- [x] Ese mail se puede volver a invitar como cuenta nueva. *(prueba automática 14/10)*
- [x] No deja eliminar tu propia cuenta ni al único director de una empresa (avisa qué hacer). *(prueba automática 14/10)*

## 16. Eliminar / achicar campañas viejas no regala créditos
- [x] Eliminar una campaña creada este mes (desde la última carga de créditos) sin personas encontradas → vuelven sus créditos. *(prueba automática 14/10)*
- [ ] Eliminar una campaña creada el mes anterior → NO vuelve nada. En el historial de créditos dice "…no vuelven porque eran de un mes ya cerrado".
- [ ] Bajar la cantidad de prospecciones de una campaña vieja → tampoco devuelve.

## 15. Cobro por empresa (paga 5 días antes) y bloqueo
- [ ] En la ficha de cada empresa, cargar "Día en que se activan sus créditos". El cuadradito dice "paga antes del …" (5 días antes).
- [ ] "Para hacer con clientes": aparece "Cobrarle el plan … tiene que pagar antes del dd/mm" 5 días antes de esa fecha. "Ya pagó" → aparece UNA sola tarea "Pagar lo de Empresa X: USD a OpenAI, USD b Prospeo, USD c Brave" → "Ya pagué" → aparece "Activarle N créditos", con botón "Activar" recién el día que le toca.
- [ ] Si el cliente paga antes de fin de mes para el mes siguiente, "Ya pagó" se anota en el mes correcto.
- [ ] Nexus Sales (director del cliente): 5 días antes ve un cartel amarillo "Pagá el plan antes del dd/mm".
- [ ] Desde noviembre 2026: si llega el día de activar y no pagó → cartel rojo "Créditos bloqueados" para todos; no puede crear/ampliar campañas, secuencias individuales, follow-ups ni Explorar. Las secuencias que ya arrancaron siguen. En Support el cuadradito dice "Créditos bloqueados".
- [ ] Al tocar "Ya pagó" se desbloquea al instante.
- [ ] Railway / Vercel siguen aparte en "Gastos fijos de Nexus" (ya no aparecen Prospeo / OpenAI / Brave ahí).
- [ ] Cada cuadradito de empresa muestra su etapa con color: "Al día. Próximo pago antes del dd/mm (en N días)", "En período de pago…", "No pagó…", "Ya pagó. Falta pagar sus proveedores…", "Todo pago. Sus créditos se activan…".
- [ ] Debajo: "Proveedores: USD x · próxima carga dd/mm (en N días)".
- [ ] Dentro de la empresa, sección "Pagos de esta empresa": los 3 pasos con fechas y cuántos días faltan, cada proveedor con su monto y botón "Ya pagué", y cuánto nos queda (lo que paga − proveedores).

## 18. Insertar prospecto (secuencia individual)
- [ ] Insertar un prospecto solo con mail (sin LinkedIn ni WhatsApp) ya no da "Error interno … NoneType" y muestra "Gmail cargado · Falta LinkedIn · Falta WhatsApp".
- [ ] Insertar con el celular escrito como lo escribe la gente ("+54 3476 362762", "3476 362762", "03476 15362762", "+54 11 6155-8852"): Nexus lo toma como WhatsApp (le agrega el 9). Celulares de otros países con su código (+598, +56, +52, +34, +44…) también. Si el número no se reconoce de ninguna forma, avisa al guardar.
- [ ] Si una secuencia individual no puede arrancar, el motivo aparece en la actividad de la campaña (antes fallaba en silencio).

## 19. Primer mensaje: nombre, rol y empresa
- [ ] Prospecto cargado a mano con nombre, empresa y rol: el primer mail / LinkedIn / WhatsApp nombra los tres (antes "Te escribo pensando en tu equipo").
- [ ] Prospecto de campaña: si tenemos la empresa, la nombra siempre (ya no exige mail corporativo ni web).
- [ ] Si no tenemos el rol o la empresa, no los inventa ni deja "tu rol".
- [ ] "Mi estilo": Nexus no le agrega la frase de rol/empresa; respeta lo que escribió el vendedor.
- [ ] "Mi estilo" con ejemplo tipo "Hola Nicolas… sos Director comercial en X": el mensaje sale con el nombre, rol y empresa del prospecto (nunca "Nicolas", "Director comercial" ni "X").
- [ ] "Mi estilo" y al prospecto le falta la empresa (o el rol): la frase que la usaba se saca o se acorta bien, sin "[Empresa]" ni huecos.

## 20. Pedido de reunión con horarios libres del calendario
- [ ] Con Google Calendar conectado: el primer mail (estructura de Nexus) cierra con "¿Te queda bien el martes 20 a las 10:00 o el miércoles 21 a las 15:00 para una llamada breve?" — dos horarios libres reales, en días distintos.
- [ ] Esos horarios no chocan con eventos de tu calendario y caen dentro del horario de la campaña.
- [ ] Nunca dos horarios pegados (ej. 17:00 y 17:30 del mismo día): días distintos, o al menos 2 h de diferencia.
- [ ] El mail no repite "Te escribo" dos veces seguidas.
- [ ] Si el prospecto acepta un horario fuera del horario de envío (ej. 20:40), la invitación de Calendar y el mail que la confirma llegan juntos (antes: invitación a la noche y mail recién a las 9).
- [ ] Si responde sin aceptar un horario (ej. solo "¿cuánto cuesta?"), no se agenda nada.
- [ ] Sin calendario conectado: el mail sale con la pregunta de siempre.
- [ ] Con "Mi estilo": se respeta tu pregunta de cierre (no se cambia por horarios).

## 21. Conversación por mail después de agendar
- [x] Simulación local con el código y la IA reales (14/10, sin mandar mails): agenda, pide mover, elige "el primero", pregunta por LinkedIn. Todo respondido bien.
- [x] "Me interesa, ¿cuánto cuesta? El jueves a las 17 me viene bien" → un solo mail: "Perfecto. Te agendé…", invitación, la respuesta al precio y "Nos vemos ahí". Dice "Te agendé", no "moví la reunión". *(simulación 14/10)*
- [x] "Al final el jueves no puedo, ¿puede ser otro día?" → cancela la invitación y contesta "Sin problema, la movemos. Tengo libres:" con un horario por día (uno por renglón), sin el día que dijo que no puede. *(simulación 14/10)*
- [x] "Dale, el primero" → agenda el primero de esa lista y manda la invitación nueva. *(simulación 14/10)*
- [x] Con reunión ya agendada, una pregunta común ("¿cómo funciona con LinkedIn?") se contesta, sin volver a confirmar la reunión ni pedir perdón. *(simulación 14/10)*
- [x] Si la respuesta queda programada para más tarde, sale el mismo texto que se decidió al recibir el mensaje (antes se volvía a armar y podía decir otra cosa). *(simulación 14/10)*
- [ ] Opcional: mañana a las 9 mirá que el mail programado que te llegue diga "Te agendé" (no "moví la reunión").

## 22. WhatsApp: primer mensaje y agenda en el momento
- [x] Primer mensaje: dice "Soy Joaquin, de CostGuard." (nunca "Joaquin (CostGuard).") y el pedido de reunión va al final, nunca pegado al saludo. *(código first_touch_polish + tests; QA Meow local pendiente)*
- [x] El prospecto acepta un horario por WhatsApp ("dale el viernes a las 9.30") → el borrador dice "Perfecto X, te reservé … ¿A qué mail te mando la invitación?" y el horario queda bloqueado en tu Calendar. *(simulación + needs_email path)*
- [x] Contesta con su mail → "Listo X, te mandé la invitación a …" y le llega la invitación en ese momento. *(invite_just_given + finalize)*
- [x] Acepta un horario por WhatsApp/LinkedIn → "Genial X, [día y hora] me queda bien. ¿Me pasás tu mail así armo la reunión…?" (o "¿Armo la reunión con X@… o preferís otro mail?" si ya lo teníamos). Todavía NO aparece nada en tu Calendar. *(chat_channel needs_email)*
- [x] Pasa o confirma el mail → recién ahí se crea la reunión en tu Calendar con su mail como invitado, y le llega la invitación. Nunca "Te agendé" sin su mail.
- [x] La reunión en Calendar tiene link de Google Meet. *(create_google_event path)*
- [x] Texto al aceptar horario: "Genial X, [día y hora] entonces." (sin "me queda bien"). *(compose rules)*
- [x] WhatsApp: un mensaje que el prospecto mandó ANTES del nuestro no aparece como respuesta. *(pre_outbound_history 13/11)*
- [ ] El prospecto acepta la invitación en Calendar → en ≤5 min el log dice "Secuencia de X terminada: aceptó la invitación de Calendar".
- [ ] Si no la aceptó: 1 hora antes, Nexus le escribe por el canal de la charla "¿seguimos en pie para hoy a las HH:MM?" (WhatsApp/LinkedIn: borrador para mandar; mail: sale solo). Si contesta "sí" → "Genial X, nos vemos a las HH:MM." y termina la secuencia.
- [ ] Si nadie confirma, la secuencia termina al llegar el horario de la reunión.
- [ ] El aviso previo suena natural ("Paso por acá a consultarte si seguimos en pie para hoy a las…") y no es siempre igual.
- [x] Privacidad / post-reunión: reunión confirmada → no leer ni auto-contestar WA (paridad Gmail; process + Meow gate + web watch). *(13/11)*
- [ ] Privacidad: con la campaña pausada o secuencia pausada por vos / no iniciada, lo que escribas en ese chat NO aparece en "Actividad de Nexus".
- [ ] Primer mensaje: "Pensé en vos como X de Y" siempre sigue con "porque…"; nunca "en pocas palabras"; estructuras distintas entre prospectos.
- [ ] Primer mensaje (todos los canales, también Mi estilo): siempre saludo → presentación → valor → pedido de reunión al final. Nunca "Hola X, ¿Te queda bien…?" arriba, nunca "Pensé en X." suelto (sigue con "ya que…"/"porque…"). *(auditoría local 15/10: 35.200 mensajes sin fallas)*
- [ ] Cuenta con otro producto (ej. ButtereX): los mensajes de LinkedIn hablan de SU producto, no de reuniones comerciales/prospección; si marca y producto se llaman igual, no repite el nombre 3 veces.
- [ ] Mi estilo: con un ejemplo cargado, 9 de cada 10 prospectos reciben tu estructura tal cual (con su nombre, rol y empresa) y 1 de cada 10 una variante leve. Roles en inglés ("Head of Sales") ya no se pierden.
- [ ] Por mail: invita directo al mail con el que le escribimos, salvo que diga "agendame a otro@…".
- [ ] Después pregunta algo ("¿cuánto sale?") → contesta sin volver a proponer la reunión. *(simulación local 14/10 ok)*
- [ ] Extensión 0.20.3 (cuando la apruebe Chrome Web Store): al tocar "Abrir WhatsApp Web" el mensaje aparece pegado solo, también si WhatsApp Web ya estaba abierto en otro chat.

## 17. Alta de empresas nuevas (solo desde Support, sin créditos regalados)
- [x] Prueba automática en producción (14/10): registro público cerrado; Support da de alta; nace con 0 créditos; el director no puede cargarse créditos ni marcarse pagado; cobro → proveedores → activar deja 50; vendedor, asignación, campaña borrador y eliminar vendedor OK. Empresa de prueba borrada. Costo: USD 0.
- [ ] Support → Empresas → "+ Nueva empresa": nombre, plan (a medida + créditos), día de activación y datos del director. Al crear se abre su ficha.
- [ ] El director entra a Nexus Sales con ese mail y contraseña y ve 0 créditos hasta que se los activás.
- [x] Plan a medida: el mes siguiente la tarea dice "Activarle N créditos" con el mismo N (no 0). *(prueba automática 14/10)*
- [x] Eliminar una campaña creada justo después de activar créditos → vuelven sus créditos. *(prueba automática 14/10)*
