# -*- coding: utf-8 -*-
"""Lista limpia: ~100 empresas SaaS LatAm hispano (sin Brasil), <~500 emp,
no competencia de Nexus (no outbound / sales engagement / AI-SDR).

Solo empresas reales — sin filas inventadas de 'Head of Sales X'.
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_100_Empresas_SaaS_LatAm_SinCompetencia.pdf"
OUT_CSV = Path.home() / "Downloads" / "Nexus_100_Empresas_SaaS_LatAm_SinCompetencia.csv"

# (#, empresa, mercado, vertical, web)
# Criterio: B2B SaaS, sede/mercado hispano, tipicamente <500 emp (verificar),
# NO sales-engagement / secuencias outbound / AI-SDR / enrichment tipo Apollo.
ROWS: list[tuple[int, str, str, str, str]] = [
    # —— Finanzas / cobros / pagos ——
    (1, "Toku", "CL/MX", "Cobranza / recurring payments", "https://trytoku.com"),
    (2, "Kushki", "EC/LatAm", "Pagos / adquirencia", "https://www.kushki.com"),
    (3, "Fintoc", "CL/MX", "Open finance / debit", "https://fintoc.com"),
    (4, "Belvo", "MX/LatAm", "Open banking / data", "https://belvo.com"),
    (5, "Conekta", "MX", "Pagos online", "https://www.conekta.com"),
    (6, "Rebill", "AR/LatAm", "Billing / suscripciones", "https://rebill.com"),
    (7, "Pomelo", "AR/LatAm", "Cards / banking infra", "https://pomelo.la"),
    (8, "Cumplo", "CL/MX/PE", "Financiamiento pyme", "https://cumplo.cl"),
    (9, "Xepelin", "CL/MX", "Working capital / fintech B2B", "https://xepelin.com"),
    (10, "Clara", "MX/CO", "Corporate cards / spend", "https://www.clara.com"),
    (11, "Koywe", "CL/LatAm", "Cripto pagos B2B", "https://www.koywe.com"),
    (12, "Clip", "MX", "Pagos / POS comercios", "https://www.clip.mx"),
    (13, "Cobru", "CO", "Pagos / links de cobro", "https://cobru.co"),
    (14, "Syncfy (Paybook)", "MX", "Open finance / datos", "https://syncfy.com"),
    (15, "Yuno", "LatAm", "Orquestación de pagos", "https://y.uno"),
    (16, "Unnax", "ES/LatAm", "Open banking / pagos", "https://www.unnax.com"),
    (17, "Cobee", "ES/MX", "Beneficios flexibles", "https://www.cobee.io"),
    (18, "Payflow", "ES/MX", "Adelanto de sueldo", "https://www.payflow.es"),
    (19, "Osigu", "LatAm", "Claims / pagos salud", "https://www.osigu.com"),
    (20, "Simetrik", "CO/LatAm", "Reconciliación / finops", "https://www.simetrik.com"),
    # —— Contable / ERP / admin pyme ——
    (21, "Contabilium", "AR", "ERP / gestión pyme", "https://www.contabilium.com"),
    (22, "Xubio", "AR/LatAm", "Contable cloud", "https://xubio.com"),
    (23, "Colppy", "AR", "Contable pyme", "https://www.colppy.com"),
    (24, "Finnegans", "AR", "ERP / gestión", "https://www.finnegans.com.ar"),
    (25, "Nubox", "CL", "Contable / nómina", "https://www.nubox.com"),
    (26, "Defontana", "CL", "ERP", "https://www.defontana.com"),
    (27, "Laudus", "CL", "Contable", "https://www.laudus.cl"),
    (28, "Bsale", "CL/PE/MX", "POS / facturación", "https://www.bsale.cl"),
    (29, "Bind ERP", "MX", "ERP", "https://bind.com.mx"),
    (30, "ContaDIGITAL", "MX", "Contable", "https://contadigital.com.mx"),
    (31, "Facturama", "MX", "Facturación CFDI", "https://www.facturama.mx"),
    (32, "Factúralo", "MX", "Facturación", "https://www.factura.lo"),
    (33, "Loggro", "CO", "ERP pyme", "https://loggro.com"),
    (34, "Qenta", "CO", "Contable / facturación", "https://qenta.com"),
    (35, "World Office", "CO", "Contable / admin", "https://www.worldoffice.com.co"),
    (36, "Helisa", "CO", "Contable / nómina", "https://www.helisa.com"),
    (37, "Treinta", "CO", "Gestión micro-pyme", "https://treinta.co"),
    (38, "Rapifac", "PE", "Facturación electrónica", "https://www.rapifac.com"),
    (39, "Tributo Simple", "AR", "Admin / impuestos monotributo", "https://tributosimple.com"),
    (40, "Holded", "ES/LatAm", "ERP / gestión pyme", "https://www.holded.com"),
    (41, "Quipu", "ES", "Facturación / gestión", "https://getquipu.com"),
    (42, "Billin", "ES", "Facturación", "https://www.billin.net"),
    (43, "Contasimple", "ES", "Facturación / gestión", "https://www.contasimple.com"),
    (44, "Stockagile", "ES", "Inventario / retail", "https://stockagile.com"),
    (45, "Declarando", "ES", "Fiscal autónomos", "https://declarando.es"),
    (46, "Maxxa", "CL", "Facturación / finanzas pyme", "https://www.maxxa.cl"),
    (47, "Dux Software", "AR", "Gestión / stock / facturación", "https://www.duxsoftware.com.ar"),
    (48, "Facturante", "AR", "Facturación electrónica", "https://www.facturante.com"),
    (49, "CENTUM", "AR", "ERP / WMS", "https://www.centum.com.ar"),
    (50, "Contagram", "AR", "ERP / gestión", "https://www.contagram.com"),
    # —— RRHH / nómina / ATS ——
    (51, "Rankmi", "CL/LatAm", "HR tech / performance", "https://www.rankmi.com"),
    (52, "Worky", "MX", "HR / nómina", "https://www.worky.mx"),
    (53, "Runa", "MX", "Payroll / HR", "https://www.runahr.com"),
    (54, "Talana", "CL/PE", "HR / nómina", "https://talana.com"),
    (55, "Nominapp", "CO", "Nómina", "https://www.nominapp.com"),
    (56, "GeoVictoria", "CL/LatAm", "Asistencia / control horario", "https://www.geovictoria.com"),
    (57, "Rex+", "CL/PE", "HR / nómina", "https://www.rexmas.com"),
    (58, "VicoHR", "CL/LatAm", "HR tech", "https://vicohr.com"),
    (59, "Lenox HR", "AR", "HR / gestión gente", "https://www.lenoxhr.com"),
    (60, "e-Sueldos", "AR", "Nómina online", "https://www.esueldos.com.ar"),
    (61, "Hiring Room", "AR", "ATS / recruiting", "https://www.hiringroom.com"),
    (62, "Get on Board", "CL/LatAm", "Recruiting / job board B2B", "https://www.getonbrd.com"),
    (63, "Pandapé", "MX/LatAm", "ATS", "https://www.pandape.com"),
    (64, "Orquest", "ES/LatAm", "Workforce / turnos retail", "https://www.orquest.com"),
    (65, "Factorial", "ES/LatAm", "HR / admin personas", "https://factorialhr.es"),
    (66, "Sesame HR", "ES/MX/LatAm", "HR / fichaje", "https://www.sesamehr.es"),
    (67, "Kenjo", "ES/LatAm", "HR SMB", "https://www.kenjo.io"),
    (68, "Bizneo", "ES/LatAm", "HR / ATS", "https://www.bizneo.com"),
    (69, "Endalia", "ES", "HR / nómina", "https://www.endalia.com"),
    (70, "TADÁ", "MX", "HR / beneficios", "https://www.tada.mx"),
    (71, "Fortia", "MX", "HR / nómina", "https://www.fortia.mx"),
    (72, "Humand", "AR/LatAm", "Comunicación interna / HR", "https://www.humand.co"),
    # —— Logística / supply ——
    (73, "SimpliRoute", "CL/LatAm", "Ruteo / last mile", "https://simpliroute.com"),
    (74, "Drivin", "CL/LatAm", "Ruteo / flota", "https://www.drivin.com"),
    (75, "QuadMinds", "AR/LatAm", "Ruteo / despacho", "https://www.quadminds.com"),
    (76, "Beetrack", "CL/LatAm", "Última milla / tracking", "https://www.beetrack.com"),
    (77, "Moova", "AR/LatAm", "Last mile / fulfillment", "https://www.moova.io"),
    (78, "Envíame", "CL/LatAm", "Shipping / couriers", "https://www.enviame.io"),
    (79, "SkydropX", "MX/LatAm", "Shipping ecommerce", "https://www.skydropx.com"),
    (80, "Chazki", "PE/LatAm", "Last mile", "https://chazki.com"),
    (81, "Nowports", "MX/LatAm", "Freight digital", "https://www.nowports.com"),
    (82, "Wherex", "CL/LatAm", "Procurement B2B", "https://www.wherex.com"),
    (83, "Riqra", "PE/LatAm", "B2B marketplace / pedidos", "https://www.riqra.com"),
    (84, "Easyvendor", "EC/LatAm", "Preventa / field sales force", "https://www.easyvendor.com"),
    # —— Ecommerce / retail SaaS ——
    (85, "Jumpseller", "CL/LatAm", "Ecommerce SMB", "https://jumpseller.com"),
    (86, "Multivende", "CL/LatAm", "Marketplaces sync", "https://www.multivende.com"),
    (87, "AgendaPro", "CL/LatAm", "Agenda / reservas (belleza/salud)", "https://agendapro.com"),
    (88, "Fudo", "AR/LatAm", "POS gastronomía", "https://fu.do"),
    (89, "Justo", "CL/LatAm", "Restaurant / delivery SaaS", "https://www.getjusto.com"),
    (90, "Toteat", "CL/LatAm", "POS gastronomía", "https://www.toteat.com"),
    (91, "Pulpos", "MX", "POS / admin retail", "https://www.pulpos.com"),
    (92, "ComunidadFeliz", "CL/LatAm", "PropTech admin comunidades", "https://comunidadfeliz.com"),
    # —— Identidad / riesgo / vertical ——
    (93, "Truora", "CO/LatAm", "Background check / KYC", "https://www.truora.com"),
    (94, "VU", "AR/LatAm", "Identity / fraud prevention", "https://www.vu.com.ar"),
    (95, "Hackmetrix", "CL/LatAm", "Cybersecurity / compliance", "https://www.hackmetrix.com"),
    (96, "Fluid Attacks", "CO/LatAm", "AppSec / pentesting SaaS", "https://fluidattacks.com"),
    (97, "Crehana", "PE/LatAm", "L&D / EdTech B2B", "https://www.crehana.com"),
    (98, "Ubits", "CO/MX", "Corporate learning", "https://www.ubits.com"),
    (99, "Kunzapp", "MX/CL", "SaaS spend / software management", "https://www.kunzapp.com"),
    (100, "Menta", "AR/LatAm", "HealthTech gestión clínica", "https://soymenta.io"),
    # —— Extra buffer a ~105 por si caen 2–3 al verificar ——
    (101, "Emblue", "AR/LatAm", "Email / marketing automation", "https://www.embluemail.com"),
    (102, "Doppler", "AR/LatAm", "Email marketing", "https://www.fromdoppler.com"),
    (103, "Botmaker", "AR/LatAm", "WhatsApp Business / chatbots", "https://botmaker.com"),
    (104, "Landbot", "ES/LatAm", "Chatbots no-code", "https://landbot.io"),
    (105, "Linkaform", "MX", "Forms / field ops", "https://www.linkaform.com"),
]


EXCLUDED_NOTE = (
    "Excluidas a propósito (competencia o fuera de ICP): Apollo, Outreach, Salesloft, Lemlist, "
    "Instantly, Reply, Clay, Amplemarket, Smartlead, HubSpot Sales-engagement, tools de "
    "secuencia LinkedIn/email tipo Nexus, y SaaS BR-only (Omie, Bling, Tiny, Conta Azul, Tray, etc.). "
    "También se dejaron afuera gigantes tipicamente &gt;500 (Siigo corporativo, Alegra global, Buk a escala, "
    "Tiendanube a escala) — priorizá mid-market."
)


def main() -> None:
    assert len(ROWS) >= 100

    # CSV
    lines = ["#,empresa,mercado,vertical,web"]
    for num, emp, mkt, vert, web in ROWS:
        lines.append(f'{num},"{emp}","{mkt}","{vert}","{web}"')
    OUT_CSV.write_text("\n".join(lines) + "\n", encoding="utf-8")

    styles = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=14, alignment=TA_CENTER, spaceAfter=4)
    sub = ParagraphStyle(
        "S", parent=styles["Normal"], fontSize=7.5, alignment=TA_CENTER,
        textColor=colors.HexColor("#374151"), spaceAfter=8, leading=10,
    )
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=7, leading=9, alignment=TA_LEFT)
    link_s = ParagraphStyle("L", parent=cell, textColor=colors.HexColor("#0A66C2"), fontSize=6.5, leading=8)

    doc = SimpleDocTemplate(
        str(OUT), pagesize=landscape(A4),
        leftMargin=8 * mm, rightMargin=8 * mm, topMargin=10 * mm, bottomMargin=10 * mm,
    )
    story = [
        Paragraph("Nexus Sales — 100+ empresas SaaS LatAm (sin Brasil, sin competencia)", title),
        Paragraph(
            "Solo <b>empresas</b> B2B SaaS · mercado hispano (AR/CL/MX/CO/PE/UY/EC/ES…) · "
            "objetivo &lt;~500 empleados (verificar en LinkedIn) · "
            "<b>no</b> tools de outbound/secuencias/AI-SDR. "
            + EXCLUDED_NOTE,
            sub,
        ),
        Spacer(1, 2),
    ]

    data = [["#", "Empresa", "Mercado", "Vertical", "Web"]]
    for num, emp, mkt, vert, web in ROWS:
        data.append([
            str(num),
            Paragraph(emp, cell),
            Paragraph(mkt, cell),
            Paragraph(vert, cell),
            Paragraph(f'<link href="{web}">{web}</link>', link_s),
        ])

    col_w = [12 * mm, 42 * mm, 28 * mm, 55 * mm, 100 * mm]
    table = Table(data, colWidths=col_w, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D1D5DB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(table)
    doc.build(story)
    print(f"OK PDF -> {OUT}")
    print(f"OK CSV -> {OUT_CSV}")
    print(f"total={len(ROWS)}")


if __name__ == "__main__":
    main()
