"""
Playbook SDR aprobado — referencias de tono y estructura por día/canal.
La IA adapta nombres, empresa vendedora ([Tuempresa]) y producto ([Producto]); no copia literal.
Personalización + problema/beneficio + CTA a reunión. Nunca cerrar la venta.
"""

from __future__ import annotations

# Día 1 · Email — primer contacto personalizado
DAY1_EMAIL_REFERENCE = """
Asunto ejemplo: Automatización de prospección para [Empresa del prospecto]
(Breve, directo, curiosidad — sin spam comercial.)

Cuerpo ejemplo (SOLO si hay research confirmado en el brief):
Hola, [Nombre]
Soy [SDR]. Vi que en [Empresa] están enfocados en [dato confirmado del brief].

Habitualmente, los directores de ventas en tu sector pierden horas semanales en tareas manuales de contacto en lugar de cerrar acuerdos. Ayudamos a empresas como la tuya a automatizar ese proceso para multiplicar reuniones mensuales.

¿Te queda bien una llamada corta este jueves a las 10:00 a. m. para ver cómo lo hacemos?
Saludos,
[SDR]

Si NO hay research confirmado, el gancho debe ser CRM suave y variado:
«Vi [Empresa] y pensé en escribirte», «Te contacto por lo que vi de [Empresa]», etc.
— sin inventar LinkedIn/crecimiento/news, sin repetir «Te escribo por tu rol» 
ni frases meta («sin ir directo al pitch», «no te vengo a vender»).

Reglas Día 1 Email:
- Gancho con INVESTIGACIÓN confirmada (empresa B2B / persona B2C). Si no hay dato: empresa o rol CRM, sin inventar.
- Problema sectorial + solución del Producto (beneficio, no features).
- CTA reunión corta. NUNCA cerrar venta.
- Largo similar al ejemplo (~70–110 palabras). PROHIBIDO relleno.
"""

# Día 1 · LinkedIn — primer contacto (si el plan arranca en LI o toque LI sin historial)
DAY1_LINKEDIN_REFERENCE = """
Estructura OBLIGATORIA LinkedIn primer contacto:

Hola [Nombre], ¿cómo estás?
Soy [SDR] de [Tuempresa].

[Una línea de contexto humano: empresa y/o rol — variada, natural, sin plantilla fija.]

[1–2 oraciones con lo MÁS impactante del Producto — beneficio concreto, NO la ficha completa.]

¿Te queda bien una videollamada corta esta semana?

Con research confirmado: en la frase de valor podés anclar 1 dato real del brief (sin inventar).
Sin research: rol + empresa CRM alcanzan. NUNCA inventes crecimiento ni news.

Reglas:
- OBLIGATORIO: «¿cómo estás?» (o «¿cómo va?») en el mismo renglón del saludo, tras una coma
- OBLIGATORIO: nombrar rol y empresa del prospecto
- Largo INTERMEDIO: ~260-420 caracteres (máx ~480). Más corto que email, más largo que WhatsApp.
- Párrafos cortos (línea en blanco). PROHIBIDO pegar description/value_proposition literales.
- Enfoque: lo más impactante del producto (reuniones, menos manual, multicanal), no features.
"""

# Día 1 · WhatsApp — primer contacto ultra breve
DAY1_WHATSAPP_REFERENCE = """
Hola [Nombre], ¿cómo va?

Soy [SDR] de [Tuempresa].

Te escribo porque ayudamos a empresas de tu sector a [beneficio concreto del Producto].

¿Tenés 5 minutos esta semana para una llamada rápida?

Reglas: MÁS corto que LinkedIn. Informal, chill. Ideal 20–35 palabras.
OBLIGATORIO 2–3 micro-párrafos (no un solo bloque).
"""

# Día 4 · LinkedIn — seguimiento sin culpa
DAY4_LINKEDIN_REFERENCE = """
Hola, [Nombre]
Paso rápido por aquí para dejar esto arriba en tu bandeja.
Olvidé comentarte que implementamos este método con equipos de empresas similares, logrando acelerar un 30% en solo un mes.
¿Te queda bien una llamada corta este jueves a las 11:00 a. m. para ver si aplica a tu equipo?
Saludos
"""

# Día 7 · WhatsApp — referencia legacy (planes custom antiguos)
DAY7_WHATSAPP_REFERENCE = """
Hola, [Nombre]. Espero que estés teniendo una buena semana.

Te escribo por aquí para ver si logramos coincidir en una llamada corta de 5 minutos.

¿Te queda mejor esta tarde o preferís que lo revisemos el próximo lunes? Quedo atento.
"""

# Día 10 · WhatsApp — seguimiento facilitar agenda (playbook B: primer WA)
DAY10_WHATSAPP_REFERENCE = DAY7_WHATSAPP_REFERENCE

# Día 10 · Email — legacy / planes custom con email en día 10
DAY10_EMAIL_REFERENCE = """
Asunto: Re: [mismo asunto del correo 1]

Hola, [Nombre]
Te escribo brevemente para dejar esto arriba en tu bandeja.
Olvidé mencionarte que hace poco ayudamos a empresas similares a implementar este sistema, logrando que su equipo comercial agendara 15 reuniones nuevas en su primer mes.
¿Te queda bien una videollamada breve este martes a las 4:00 p. m.?
Saludos,
[SDR]
"""

# Día 7 · Email — mismo hilo (playbook B: email antes del primer WA)
DAY7_EMAIL_REFERENCE = DAY10_EMAIL_REFERENCE

# Día 13 · LinkedIn — reactivar con recurso (NUNCA "¿pudiste leer?")
DAY13_LINKEDIN_REFERENCE = """
Hola, [Nombre]
Paso rápido por aquí para dejar esto arriba.
Olvidé comentarte que con equipos similares logramos [beneficio distinto / dato nuevo] en pocas semanas.
¿Te queda bien una llamada corta esta semana para ver si aplica a tu equipo?
Saludos
"""

# Día 16 · WhatsApp — legacy break-up
DAY16_WHATSAPP_REFERENCE = """
Hola [Nombre], ¿cómo va? Asumo que estás con otras prioridades en este momento.
Si más adelante querés que veamos [Producto] para [Empresa], avisame y coordinamos.
¡Un abrazo!
[SDR] de [Tuempresa].
"""

# Día 16 · Email — ángulo / break-up suave por correo
DAY16_EMAIL_REFERENCE = """
Asunto: Re: [mismo asunto del correo 1]

Hola, [Nombre]
Te escribo una última vez por este canal por si el timing no era el indicado.
Si más adelante querés ver [Producto] para [Empresa], avisame y coordinamos 10 minutos.
Saludos,
[SDR]
"""

# Día 19 · WhatsApp — break-up suave (playbook B: segundo WA al cierre)
DAY19_WHATSAPP_REFERENCE = DAY16_WHATSAPP_REFERENCE

# Día 19 · Email — cierre definitivo (legacy)
DAY19_EMAIL_REFERENCE = """
Asunto ejemplo: Prospección en [Empresa]

Hola, [Nombre]
Te escribo por última vez para no ocupar más espacio en tu bandeja. Asumo que no es el timing indicado por ahora.
Más adelante volveré a escribirte por si las prioridades cambian. Si preferís que lo veamos antes, avisame por acá.
Saludos,
[SDR]
"""

PLAYBOOK_REFERENCE_BY_STEP: dict[tuple[int, str], str] = {
    (1, "email"): DAY1_EMAIL_REFERENCE,
    (1, "linkedin"): DAY1_LINKEDIN_REFERENCE,
    (1, "whatsapp"): DAY1_WHATSAPP_REFERENCE,
    (4, "linkedin"): DAY4_LINKEDIN_REFERENCE,
    (7, "email"): DAY7_EMAIL_REFERENCE,
    (7, "whatsapp"): DAY7_WHATSAPP_REFERENCE,  # custom / legacy
    (7, "linkedin"): DAY4_LINKEDIN_REFERENCE,
    (10, "whatsapp"): DAY10_WHATSAPP_REFERENCE,
    (10, "email"): DAY10_EMAIL_REFERENCE,  # custom / legacy
    (13, "linkedin"): DAY13_LINKEDIN_REFERENCE,
    (16, "email"): DAY16_EMAIL_REFERENCE,
    (16, "whatsapp"): DAY16_WHATSAPP_REFERENCE,  # custom / legacy
    (19, "whatsapp"): DAY19_WHATSAPP_REFERENCE,
    (19, "email"): DAY19_EMAIL_REFERENCE,  # custom / legacy
}

# Fallback por canal cuando el plan del usuario usa (día, canal) fuera del mapa default.
_CHANNEL_FALLBACK: dict[str, str] = {
    "email": DAY1_EMAIL_REFERENCE,
    "linkedin": DAY1_LINKEDIN_REFERENCE,
    "whatsapp": DAY1_WHATSAPP_REFERENCE,
}


def approved_playbook_reference(*, step_day: int, channel: str) -> str:
    ch = str(channel or "").strip().lower()
    key = (int(step_day), ch)
    block = PLAYBOOK_REFERENCE_BY_STEP.get(key) or _CHANNEL_FALLBACK.get(ch, "")
    if not block:
        return ""
    return f"\nREFERENCIA APROBADA DEL PLAYBOOK (adaptá, no copies literal):\n{block.strip()}\n"
