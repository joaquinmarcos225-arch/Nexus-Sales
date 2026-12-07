"""Genera Competencia-Nexus.pdf y Competencia-Nexus.docx (una carilla por competidor).

Para editar: cambiá COMPETIDORES acá y volvé a correr, o editá directo el .docx.
Uso: python docs/competencia/generar_competencia.py
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT_DIR = Path(__file__).resolve().parent
TITLE = "Competencia de Nexus Sales"
SUBTITLE = "Una carilla por competidor, del más conocido al menos conocido. Precios y reseñas relevados en octubre 2026."

COMPETIDORES: list[dict] = [
    {
        "nombre": "ZoomInfo",
        "categoria": "Base de datos B2B enterprise",
        "precio": "Sin precio público. Contratos típicos de US$15.000 a US$40.000+ por año.",
        "que_es": "La base de contactos y empresas más grande del mercado (500M+ contactos), con señales de intención de compra y organigramas.",
        "contras": [
            "Carísimo: inaccesible para pymes y equipos chicos.",
            "Precio oculto: hay que pasar por demo y negociación.",
            "Contrato anual obligatorio, difícil de cancelar.",
            "Teléfonos móviles con 60-70% de acierto según tests independientes.",
            "Cobertura débil en Europa y casi nula en pymes de LatAm.",
            "No hace secuencias multicanal propias de WhatsApp.",
            "Plataforma pesada: requiere capacitación y un admin.",
        ],
        "bien": "Señales de intención (empresas que están contratando o investigando un tema) y organigramas.",
    },
    {
        "nombre": "HubSpot Sales Hub",
        "categoria": "CRM + secuencias (con agente de prospección IA)",
        "precio": "Secuencias desde Sales Hub Professional, ~US$90-100 por usuario/mes, más cargo de onboarding. Datos con créditos aparte.",
        "que_es": "El CRM más usado por pymes. Tiene secuencias de email, tareas y un agente IA de prospección.",
        "contras": [
            "Las secuencias solo vienen en planes caros (Professional en adelante).",
            "Cobra por usuario: con 10 vendedores el costo se dispara.",
            "Cargo de onboarding obligatorio en planes Pro/Enterprise.",
            "No tiene base de contactos propia fuerte: los datos son con créditos extra.",
            "WhatsApp solo para contactos que ya dieron consentimiento; no sirve para prospección en frío.",
            "Secuencias centradas en email; LinkedIn solo como tarea manual.",
            "Es un CRM grande: lleva semanas configurarlo bien.",
        ],
        "bien": "Todo queda en la ficha del contacto (historial completo) y se integra con todo.",
    },
    {
        "nombre": "Apollo.io",
        "categoria": "Base de datos + secuencias todo en uno",
        "precio": "Plan gratis. Pagos de US$49 a US$149 por usuario/mes. Créditos extra a US$0,20.",
        "que_es": "Base de 275M de contactos con secuencias de email, llamadas y tareas de LinkedIn en una sola herramienta.",
        "contras": [
            "~65% de los mails de la base no están verificados; con el filtro de verificados quedan ~96M.",
            "Rebotes reales de 15-35% según reseñas, contra el 97% de precisión que promete.",
            "Un teléfono cuesta 8 créditos (un mail cuesta 1).",
            "Los créditos vencen cada mes, no se acumulan.",
            "Cobra por usuario: caro desde 5 vendedores.",
            "No calienta los buzones de mail; la entregabilidad es floja.",
            "Errores frecuentes en el marcador y la extensión de Chrome (reseñas G2).",
            "Trustpilot ~3/5 por disputas de cobro y suspensiones de cuentas.",
            "No tiene WhatsApp.",
        ],
        "bien": "Plan gratis para probar, y búsqueda + envío en un solo lugar.",
    },
    {
        "nombre": "Outreach",
        "categoria": "Plataforma de secuencias enterprise",
        "precio": "Sin precio público. Reportado en ~US$100-160 por usuario/mes, contrato anual.",
        "que_es": "La plataforma de 'sales engagement' de los equipos grandes de EE.UU.: secuencias, llamadas, forecast.",
        "contras": [
            "Precio oculto y contratos anuales con mínimo de usuarios.",
            "No trae base de contactos: hay que comprar datos aparte.",
            "Configuración compleja; necesita un administrador dedicado.",
            "Pensado para EE.UU.: sin foco en WhatsApp ni LatAm.",
            "Caro para pymes: se paga por usuario.",
        ],
        "bien": "Reportes de equipo y de rendimiento por secuencia muy completos.",
    },
    {
        "nombre": "Salesloft",
        "categoria": "Plataforma de secuencias enterprise",
        "precio": "Sin precio público. Reportado en ~US$125+ por usuario/mes, contrato anual.",
        "que_es": "Competidor directo de Outreach: cadencias, llamadas, coaching y forecast para equipos grandes.",
        "contras": [
            "Precio oculto, por usuario y con contrato anual.",
            "Sin base de contactos propia.",
            "Curva de aprendizaje alta.",
            "Sin WhatsApp nativo para prospección.",
            "Orientado a empresas grandes, no a pymes de LatAm.",
        ],
        "bien": "Tablero diario del vendedor: qué tiene que hacer hoy, en orden.",
    },
    {
        "nombre": "Lusha",
        "categoria": "Datos de contacto (self-serve)",
        "precio": "Gratis 40 créditos/mes. Pagos desde US$37,45 por usuario/mes.",
        "que_es": "Extensión y plataforma para sacar mail y teléfono de un contacto, rápido y barato.",
        "contras": [
            "Cobertura baja: en un test encontró el mail de solo el 31% de 300 contactos.",
            "No sirve como fuente principal para un equipo con cuota.",
            "Sin filtrado de 'no llamar' ni cumplimiento fuerte en Europa.",
            "Secuencias muy básicas; no es multicanal.",
            "Cobertura débil en LatAm.",
        ],
        "bien": "Compra sin hablar con ventas y resultado inmediato.",
    },
    {
        "nombre": "Lemlist",
        "categoria": "Cold email + LinkedIn personalizado",
        "precio": "US$39-69/mes solo email; Multichannel Expert US$99-109 por usuario/mes.",
        "que_es": "Herramienta de cold email con la mejor personalización (imágenes y videos personalizados) y LinkedIn.",
        "contras": [
            "Cobra por usuario: 5 vendedores en multicanal ~US$495/mes, 10 ~US$990/mes.",
            "Limita el envío: más de ~40 mails/día por buzón puede marcar la cuenta.",
            "Entregabilidad reportada más floja que Instantly/Smartlead.",
            "Base de datos limitada.",
            "No tiene WhatsApp.",
            "No sirve para mandar volumen.",
        ],
        "bien": "Personalización profunda; la mejor tasa de respuesta positiva en tests (1,2%).",
    },
    {
        "nombre": "Instantly",
        "categoria": "Cold email masivo",
        "precio": "Desde US$37-47/mes (Growth) a US$97/mes (Hypergrowth). Precio fijo, no por usuario.",
        "que_es": "La herramienta de cold email con mejor entregabilidad: buzones ilimitados y calentamiento incluido.",
        "contras": [
            "Solo email: no hace LinkedIn, WhatsApp ni llamadas.",
            "El plan barato limita a 5.000 mails y 1.000 contactos, sin A/B ni bandeja completa.",
            "La base de leads (SuperSearch) y el CRM se pagan aparte.",
            "Costo real con dominios y Google Workspace: US$150-200/mes.",
            "Entregabilidad avanzada (SISR) cuesta US$358/mes.",
            "Reportes limitados.",
        ],
        "bien": "Precio fijo con usuarios ilimitados, calentamiento de buzones y bandeja única (Unibox).",
    },
    {
        "nombre": "Clay",
        "categoria": "Enriquecimiento de datos en cascada",
        "precio": "Desde US$149-185/mes (2.000 créditos). Profesional US$349. Enterprise US$5.000+/mes.",
        "que_es": "Planilla inteligente que consulta más de 200 proveedores de datos en cascada y usa IA para investigar.",
        "contras": [
            "Complejo: hay que armar las tablas y flujos uno mismo.",
            "No es una base propia; depende de los proveedores conectados.",
            "No manda mensajes: necesita otra herramienta de secuencias.",
            "Los créditos se consumen rápido; costo difícil de predecir.",
            "Pensado para perfiles técnicos de growth, no para vendedores.",
        ],
        "bien": "Cascada: si un proveedor no encuentra el dato, prueba el siguiente.",
    },
    {
        "nombre": "Seamless.AI",
        "categoria": "Búsqueda de contactos en tiempo real",
        "precio": "Plan gratis; pagos con precio a cotizar.",
        "que_es": "Buscador de contactos que 'encuentra en tiempo real' mails y teléfonos.",
        "contras": [
            "Mails con 60-75% de acierto y teléfonos con 45-60% según tests.",
            "Precio oculto en los planes pagos.",
            "Reseñas de renovaciones automáticas difíciles de cancelar.",
            "Sin secuencias multicanal reales.",
            "Cobertura LatAm débil.",
        ],
        "bien": "Búsqueda simple y rápida desde una sola caja.",
    },
    {
        "nombre": "Cognism",
        "categoria": "Datos B2B enterprise (Europa)",
        "precio": "Sin precio público. ~US$15.000-25.000/año de plataforma + US$1.500-2.500 por usuario/año.",
        "que_es": "Base de datos fuerte en Europa, con teléfonos verificados por personas (Diamond Data) y cumplimiento GDPR.",
        "contras": [
            "Muy caro y solo por venta con demo.",
            "Los teléfonos verificados a mano son solo ~10M registros (2,3% de la base).",
            "En el resto de la base, 62,5% de los teléfonos estaban incompletos en un test.",
            "Cobertura floja en pymes y fuera de Europa/EE.UU.",
            "No hace secuencias.",
        ],
        "bien": "Teléfonos verificados por personas y filtrado de 'no llamar'.",
    },
    {
        "nombre": "Kommo",
        "categoria": "CRM de WhatsApp / mensajería",
        "precio": "Desde US$15 por usuario/mes; automatizaciones y Salesbot desde Advanced (~US$25-28).",
        "que_es": "CRM conversacional (ex amoCRM) con WhatsApp, Instagram, Facebook y Telegram, muy usado en LatAm.",
        "contras": [
            "Sirve para quien ya te escribió: no busca prospectos nuevos.",
            "Sin base de contactos ni enriquecimiento.",
            "La IA y las automatizaciones solo en planes más caros o vía marketplace.",
            "Sin email marketing propio.",
            "Facturación mínima de 6 meses.",
            "Curva de aprendizaje pronunciada para equipos sin experiencia en CRM.",
        ],
        "bien": "Embudo visual por etapas y chatbot sin código.",
    },
    {
        "nombre": "RocketReach",
        "categoria": "Datos de contacto",
        "precio": "Desde ~US$27-33/mes.",
        "que_es": "Buscador de mails y teléfonos para búsquedas puntuales.",
        "contras": [
            "Límite bajo de búsquedas en los planes baratos.",
            "Teléfonos solo en planes más caros.",
            "Precisión variable según región; LatAm floja.",
            "No hace secuencias multicanal.",
        ],
        "bien": "Barato y fácil para búsquedas individuales.",
    },
    {
        "nombre": "Reply.io",
        "categoria": "Secuencias multicanal (incluye WhatsApp)",
        "precio": "US$49 por usuario/mes (email) o US$89 (multicanal). LinkedIn +US$69/cuenta; llamadas/SMS +US$29/cuenta.",
        "que_es": "Secuencias con email, LinkedIn, llamadas, SMS y WhatsApp, con base de 1.000M de contactos y agente IA (Jason AI).",
        "contras": [
            "WhatsApp es solo semiautomático.",
            "LinkedIn y llamadas se pagan aparte por cuenta: el precio real sube mucho.",
            "La IA (Jason AI) cuesta US$500-1.500+/mes extra.",
            "Solo 50 créditos de datos por mes en el plan multicanal.",
            "Cobra por usuario.",
            "Interfaz cargada; lleva tiempo dominarla.",
        ],
        "bien": "Secuencias con condiciones entre canales y reportes por canal.",
    },
    {
        "nombre": "Smartlead",
        "categoria": "Cold email para agencias",
        "precio": "Desde US$39/mes (precio fijo). Mails verificados +US$59/mes.",
        "que_es": "Envío de cold email con buzones ilimitados, ideal para agencias con muchos clientes.",
        "contras": [
            "Bugs y problemas de estabilidad recurrentes en reseñas.",
            "No tiene base de datos propia.",
            "Solo email: sin LinkedIn ni WhatsApp nativos.",
            "Configuración técnica.",
            "Los buzones se pagan aparte (SmartSenders).",
        ],
        "bien": "Portal marca blanca y subcuentas por cliente.",
    },
    {
        "nombre": "Waalaxy",
        "categoria": "Automatización de LinkedIn",
        "precio": "€19 a €69 por usuario/mes.",
        "que_es": "Automatiza invitaciones y mensajes de LinkedIn; el plan Business suma email.",
        "contras": [
            "Automatizar LinkedIn arriesga restricciones de la cuenta.",
            "Límite de 300-800 invitaciones por mes.",
            "Email solo en el plan más caro.",
            "No tiene WhatsApp.",
            "Pocos créditos para encontrar mails (25 en el plan base).",
        ],
        "bien": "Muy fácil de usar y barato para empezar.",
    },
    {
        "nombre": "Respond.io",
        "categoria": "Bandeja omnicanal de mensajería",
        "precio": "Planes desde ~US$79/mes (verificar).",
        "que_es": "Bandeja para atender WhatsApp, Instagram, Messenger y otros canales con equipo y automatizaciones.",
        "contras": [
            "Enfocado en atención y soporte, no en prospección.",
            "Sin base de contactos ni secuencias en frío.",
            "Costo sube con contactos activos y usuarios.",
        ],
        "bien": "Bandeja única de todos los canales con asignación al vendedor.",
    },
    {
        "nombre": "Kaspr",
        "categoria": "Datos desde LinkedIn (Europa)",
        "precio": "Gratis limitado; desde €45-49/mes por usuario (anual).",
        "que_es": "Extensión de Chrome que muestra mail y teléfono al mirar un perfil de LinkedIn. Es de Cognism.",
        "contras": [
            "Los mails 'ilimitados' tienen tope de exportación.",
            "Pocos créditos de teléfono por mes.",
            "Depende de que el perfil de LinkedIn esté actualizado.",
            "Sin precisión auditada por terceros.",
            "Sin señales de intención ni secuencias.",
            "Foco en Europa.",
        ],
        "bien": "Muestra el dato justo donde el vendedor ya está mirando.",
    },
    {
        "nombre": "UpLead",
        "categoria": "Datos verificados",
        "precio": "Desde US$74/mes (anual) o US$99/mes.",
        "que_es": "Base de contactos con verificación de mail en tiempo real.",
        "contras": [
            "Base más chica que Apollo o ZoomInfo.",
            "No hace secuencias ni outreach.",
            "Cobertura de LatAm limitada.",
        ],
        "bien": "Garantía de 95% de precisión: devuelve el crédito si el mail rebota.",
    },
    {
        "nombre": "11x (Alice)",
        "categoria": "SDR con IA autónomo",
        "precio": "Desde US$3.750/mes con contrato anual (~US$45.000/año).",
        "que_es": "'Vendedora IA' que investiga, escribe y hace seguimiento sola.",
        "contras": [
            "Muy caro y con contrato anual obligatorio.",
            "Hay que pasar por demo para contratar.",
            "Mensajes genéricos cuando sube el volumen (reseñas G2/Reddit 2026).",
            "No publica precio de excedentes.",
            "Onboarding largo.",
            "Sin WhatsApp ni foco en LatAm.",
        ],
        "bien": "Incluye buzones, calentamiento y sincronización con CRM en el precio.",
    },
    {
        "nombre": "Artisan (Ava)",
        "categoria": "SDR con IA autónomo",
        "precio": "Sin precio público para empresas; reportado US$2.000-5.000/mes.",
        "que_es": "'Ava', vendedora IA que promete reemplazar al SDR.",
        "contras": [
            "Mensajes 'robóticos' y 'obviamente IA' según reseñas.",
            "Casos de 20.000 mensajes y 3.000 invitaciones con cero reuniones.",
            "Sin calentamiento de mail ni infraestructura de envío.",
            "Contratos que atan aunque no haya resultados.",
            "Alta rotación de clientes.",
            "G2 más bajo entre los SDR IA (3,8/5).",
            "Riesgo para la reputación de la marca del cliente.",
        ],
        "bien": "Marketing muy fuerte (idea de 'contratar' un empleado IA).",
    },
    {
        "nombre": "Amplemarket",
        "categoria": "Plataforma multicanal con IA",
        "precio": "Sin precio público; ~US$3.200 por usuario/año con compromiso multianual.",
        "que_es": "Datos + secuencias multicanal + IA, con una persona que aprueba antes de enviar.",
        "contras": [
            "Precio oculto y contratos de varios años.",
            "Caro por usuario.",
            "Sin foco en WhatsApp ni LatAm.",
        ],
        "bien": "IA con aprobación humana antes de enviar.",
    },
    {
        "nombre": "HeyReach",
        "categoria": "Automatización de LinkedIn para agencias",
        "precio": "US$79 por cuenta de LinkedIn/mes; agencias US$999/mes; ilimitado US$2.999/mes.",
        "que_es": "Automatiza muchas cuentas de LinkedIn a la vez, sin cobrar por usuario.",
        "contras": [
            "Solo LinkedIn: el email depende de Instantly o Smartlead.",
            "Sin WhatsApp, llamadas ni base de datos.",
            "Automatizar LinkedIn a escala arriesga restricciones.",
            "Los planes de agencia piden proxies propios.",
        ],
        "bien": "No cobra por usuario, solo por cuenta que envía.",
    },
    {
        "nombre": "La Growth Machine",
        "categoria": "Multicanal LinkedIn + email",
        "precio": "€60 a €120 por identidad/mes.",
        "que_es": "Secuencias de LinkedIn, email, llamadas y X con bandeja unificada.",
        "contras": [
            "No tiene WhatsApp.",
            "Cada identidad (vendedor) se cobra aparte.",
            "Solo 250-1.000 leads enriquecidos por mes.",
            "Límite de campañas activas en planes bajos.",
        ],
        "bien": "Bandeja multicanal y rotación de buzones.",
    },
    {
        "nombre": "Clientify",
        "categoria": "CRM + marketing con WhatsApp",
        "precio": "Desde €39/mes (anual).",
        "que_es": "CRM todo en uno en español, con WhatsApp API, email marketing y automatizaciones.",
        "contras": [
            "No busca prospectos nuevos: trabaja con tu base.",
            "Sin datos de contacto B2B.",
            "Más marketing que prospección en frío.",
        ],
        "bien": "Flujos multicanal: si no abre el mail, manda WhatsApp automático.",
    },
    {
        "nombre": "AiSDR",
        "categoria": "SDR con IA económico",
        "precio": "US$250 a US$2.500/mes según contactos. Alta sin demo.",
        "que_es": "SDR con IA centrado en email, con un 'estratega' que arma la campaña.",
        "contras": [
            "Casi solo email.",
            "Datos dependen de integraciones, no tiene base propia.",
            "Herramientas de entregabilidad mínimas.",
            "Sin voz ni investigación avanzada.",
            "Sin WhatsApp ni foco LatAm.",
        ],
        "bien": "Precio publicado, alta sin demo y campaña armada en ~20 minutos.",
    },
    {
        "nombre": "Origami (origami.chat)",
        "categoria": "Prospección con IA por chat + secuencias (competidor directo)",
        "precio": "Gratis 1.000 créditos (30 filas, sin exportar ni mails). Starter US$29/mes (2.000 créditos), Pro ~US$129/mes (9.000). Recarga US$22 cada 1.000. Sin cobro por usuario.",
        "que_es": "Escribís tu cliente ideal en una frase y un agente busca en vivo en 15+ fuentes (Google Maps, LinkedIn, búsquedas de empleo, rondas de inversión), arma una planilla, consigue mails y teléfonos y los mete en secuencias de email y LinkedIn.",
        "contras": [
            "Celulares carísimos en créditos: 15 créditos por teléfono contra 3 por mail; prospectar por teléfono vacía el plan rápido.",
            "Gasto de créditos difícil de prever: usuarios dicen que el consumo es 'ambiguo'.",
            "Resultados que cambian: dos búsquedas casi iguales devuelven listas distintas, porque cada lista la arma el agente en el momento.",
            "Lento: cada lista tarda minutos, no segundos como una base de datos.",
            "Difícil de afinar: usuarios piden poder definir con más precisión qué buscan; resultados ruidosos si el prompt no es bueno.",
            "Usuarios reportan que no valida bien los mails (riesgo de quemar el dominio) y que no da casillas de envío.",
            "Sin API pública: no se integra en automatizaciones propias.",
            "Fuerte en negocios locales de EE.UU. (Google Maps); débil en empresas tecnológicas y enterprise.",
            "Sin WhatsApp, sin agenda automática de reuniones y sin foco LatAm ni español.",
            "Muy nuevo (2024): casi sin reseñas independientes (3 en G2, ninguna en Product Hunt ni Trustpilot).",
        ],
        "bien": "Pedir la lista en lenguaje natural ('dentistas en Dallas con 4+ estrellas'), búsqueda en vivo (no base vieja), descarta contactos que ya están en tu CRM, señales de compra (inversión, contrataciones) y secuenciador incluido sin costo por usuario.",
    },
    {
        "nombre": "Leadsales",
        "categoria": "CRM de WhatsApp simple (México)",
        "precio": "Desde ~US$7 por usuario/mes; ~US$84/mes para 3 usuarios.",
        "que_es": "El CRM de WhatsApp más simple de LatAm, para pymes que venden por chat.",
        "contras": [
            "No busca prospectos nuevos.",
            "IA y reportes limitados.",
            "Chatbot básico.",
            "Poco multicanal (WhatsApp, Facebook, Instagram).",
        ],
        "bien": "Se configura en minutos: simpleza extrema.",
    },
    {
        "nombre": "Moreleads",
        "categoria": "SDR con IA para LatAm (Brasil)",
        "precio": "Sin precio público.",
        "que_es": "IA que arma listas, aborda por LinkedIn, email y WhatsApp, y agenda reuniones. Clientes en Brasil, México y Colombia.",
        "contras": [
            "Equipo muy chico (~4 personas) y empresa nueva (2022).",
            "Producto y comunicación en portugués primero.",
            "Precio oculto.",
            "Automatiza LinkedIn: riesgo de restricciones.",
        ],
        "bien": "Promesa clara: 'reuniones agendadas sin SDR'.",
    },
    {
        "nombre": "Lymera",
        "categoria": "Revenue OS para B2B LatAm (México)",
        "precio": "Sin precio público.",
        "que_es": "Agentes IA que prospectan y califican por WhatsApp en español con metodología SPIN.",
        "contras": [
            "Empresa de 2026 con ~4 personas.",
            "Precio oculto; venta por demo.",
            "Sin base de datos propia visible.",
            "Implementación de hasta 4 semanas.",
        ],
        "bien": "Mensaje de venta: 'en LatAm nadie responde mails fríos, los decisores están en WhatsApp'. Calificación SPIN.",
    },
]

NAVY = colors.HexColor("#1f2a44")
ACCENT = colors.HexColor("#c0392b")


def _styles() -> dict[str, ParagraphStyle]:
    base = dict(fontName="Helvetica", alignment=TA_LEFT)
    return {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=24, leading=28, textColor=NAVY),
        "sub": ParagraphStyle("sub", fontSize=10, leading=14, textColor=colors.grey, **base),
        "idx": ParagraphStyle("idx", fontSize=10.5, leading=15, **base),
        "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=NAVY),
        "cat": ParagraphStyle("cat", fontSize=11, leading=14, textColor=colors.grey, **base),
        "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=NAVY),
        "body": ParagraphStyle("body", fontSize=10.5, leading=14, **base),
        "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=ACCENT, spaceBefore=6),
        "h2ok": ParagraphStyle("h2ok", fontName="Helvetica-Bold", fontSize=12, leading=16, textColor=colors.HexColor("#1e7d4f"), spaceBefore=6),
        "con": ParagraphStyle("con", fontSize=11, leading=15, **base),
    }


def _anchor(i: int) -> str:
    return f"comp{i}"


def build_pdf(path: Path) -> None:
    st = _styles()
    story: list = [
        Paragraph(TITLE, st["title"]),
        Spacer(1, 6),
        Paragraph(SUBTITLE, st["sub"]),
        Spacer(1, 4),
        Paragraph("Tocá un nombre para ir a su página. También podés buscar con Ctrl+F o usar los marcadores del lector.", st["sub"]),
        Spacer(1, 12),
    ]
    rows = []
    for i, c in enumerate(COMPETIDORES, start=1):
        link = f'<a href="#{_anchor(i)}" color="#1f2a44"><u>{c["nombre"]}</u></a>'
        rows.append([Paragraph(f"{i}.", st["idx"]), Paragraph(link, st["idx"]), Paragraph(c["categoria"], st["idx"]), Paragraph(f"pág. {i + 1}", st["idx"])])
    table = Table(rows, colWidths=[1 * cm, 5 * cm, 9 * cm, 2 * cm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
    story.append(table)

    for i, c in enumerate(COMPETIDORES, start=1):
        story.append(PageBreak())
        story.append(Paragraph(f'<a name="{_anchor(i)}"/>{i}. {c["nombre"]}', st["h1"]))
        story.append(Paragraph(c["categoria"], st["cat"]))
        story.append(Spacer(1, 10))
        story.append(Paragraph("Precio", st["label"]))
        story.append(Paragraph(c["precio"], st["body"]))
        story.append(Spacer(1, 6))
        story.append(Paragraph("Qué es", st["label"]))
        story.append(Paragraph(c["que_es"], st["body"]))
        story.append(Spacer(1, 8))
        story.append(Paragraph("Contras", st["h2"]))
        story.append(
            ListFlowable(
                [ListItem(Paragraph(x, st["con"]), leftIndent=12) for x in c["contras"]],
                bulletType="bullet",
                start="-",
                leftIndent=14,
            )
        )
        story.append(Spacer(1, 8))
        story.append(Paragraph("Lo que hace bien (para copiar)", st["h2ok"]))
        story.append(Paragraph(c["bien"], st["body"]))

    def _on_page(canvas, doc):
        page = canvas.getPageNumber()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Nexus Sales - Competencia - pág. {page}")

    class _Doc(SimpleDocTemplate):
        def afterFlowable(self, flowable):
            if isinstance(flowable, Paragraph) and flowable.style.name == "h1":
                key = f"bm{self.page}"
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(flowable.getPlainText(), key, level=0)

    doc = _Doc(
        str(path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=TITLE,
        author="Nexus Sales",
    )
    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)


def build_docx(path: Path) -> None:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(TITLE, level=0)
    doc.add_paragraph(SUBTITLE)
    doc.add_paragraph("Buscá por nombre con Ctrl+F o desde el Panel de navegación (Vista > Panel de navegación).")
    for i, c in enumerate(COMPETIDORES, start=1):
        doc.add_paragraph(f"{i}. {c['nombre']} - {c['categoria']}")
    for i, c in enumerate(COMPETIDORES, start=1):
        doc.paragraphs[-1].add_run().add_break(WD_BREAK.PAGE)
        doc.add_heading(f"{i}. {c['nombre']}", level=1)
        cat = doc.add_paragraph(c["categoria"])
        cat.runs[0].font.color.rgb = RGBColor(0x80, 0x80, 0x80)
        p = doc.add_paragraph()
        p.add_run("Precio: ").bold = True
        p.add_run(c["precio"])
        p = doc.add_paragraph()
        p.add_run("Qué es: ").bold = True
        p.add_run(c["que_es"])
        doc.add_heading("Contras", level=2)
        for x in c["contras"]:
            doc.add_paragraph(x, style="List Bullet")
        doc.add_heading("Lo que hace bien (para copiar)", level=2)
        doc.add_paragraph(c["bien"])
    doc.save(str(path))


if __name__ == "__main__":
    pdf = OUT_DIR / "Competencia-Nexus.pdf"
    docx = OUT_DIR / "Competencia-Nexus.docx"
    build_pdf(pdf)
    build_docx(docx)
    print(pdf)
    print(docx)
