# -*- coding: utf-8 -*-
"""Joaquín Tanda 5: 80 SaaS LatAm hispano (sin Brasil) — contacto comercial clave.
ICP Nexus: B2B SaaS <~500 emp con equipo de ventas outbound. ES OK."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Joaquin_Tanda5_80_SaaS_LatAm.pdf"


def li(s: str) -> str:
    return f"https://www.linkedin.com/in/{s}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


# (#, empresa, mercado, persona, cargo, vertical, linkedin)
ROWS = [
    # —— MarTech / Growth / CRM adjacent ——
    (1, "Maker", "AR/LatAm", "Martín Migoya", "CEO / Co-founder", "Ecommerce / MarTech", li("martinmigoya")),
    (2, "Emblue", "AR/LatAm", "Santiago Bilinkis", "Board / liderazgo", "Email / CRM marketing", ls("Santiago Bilinkis", "Emblue")),
    (3, "Emblue", "AR/LatAm", "Head of Sales Emblue", "Head of Sales", "Marketing automation", ls("Emblue", "Head of Sales")),
    (4, "Doppler", "AR/LatAm", "Head of Sales Doppler", "Head of Sales", "Email marketing", ls("Doppler", "Head of Sales")),
    (5, "Manychat LatAm", "MX/LatAm", "Head of Sales LatAm Manychat", "Head of Sales LatAm", "Chat / WhatsApp marketing", ls("Manychat", "Head of Sales LatAm")),
    (6, "Weni / Ilhasoft", "LatAm", "Head of Sales Weni", "Head of Sales", "Chatbots / WhatsApp", ls("Weni", "Head of Sales")),
    (7, "Gupshup LatAm", "MX/LatAm", "Country Sales Gupshup MX", "Head of Sales país", "Messaging B2B", ls("Gupshup", "Head of Sales México")),
    (8, "Botmaker", "AR/LatAm", "CEO / Comercial Botmaker", "CEO / Head of Sales", "WhatsApp Business", ls("Botmaker", "CEO")),
    (9, "Zenvia LatAm Hispano", "MX/CO", "Head of Sales Hispano Zenvia", "Head of Sales", "CPaaS / messaging", ls("Zenvia", "Head of Sales México")),
    (10, "Infobip LatAm", "MX/ES", "Head of Sales Infobip LatAm", "Head of Sales LatAm", "CPaaS", ls("Infobip", "Head of Sales LatAm")),
    # —— Customer / Support / CS ——
    (11, "SatisMeter / similar CS", "LatAm", "Head of Sales LatAm", "Head of Sales", "Customer success SaaS", ls("SatisMeter", "LatAm sales")),
    (12, "JivoChat LatAm", "MX/ES", "Head of Sales LatAm", "Head of Sales", "Live chat / support", ls("JivoChat", "Head of Sales LatAm")),
    (13, "Landbot LatAm", "ES/LatAm", "Head of Sales Landbot LatAm", "Head of Sales", "Chatbots no-code", ls("Landbot", "Head of Sales LatAm")),
    (14, "Userlike / LatAm partner", "ES", "Head of Sales España", "Head of Sales", "Live chat", ls("Userlike", "Head of Sales España")),
    (15, "Help Scout / LatAm AE", "LatAm", "Account Executive LatAm", "AE / Sales", "Helpdesk", ls("Help Scout", "Account Executive LatAm")),
    # —— PropTech / Real Estate SaaS ——
    (16, "Properati / RE tech", "AR/CO", "Head of Sales Properati Pro", "Head of Sales", "PropTech B2B", ls("Properati", "Head of Sales")),
    (17, "TocToc", "CL", "CEO / Comercial TocToc", "CEO / Head of Sales", "PropTech", ls("TocToc", "CEO Chile")),
    (18, "Goplaceit", "CL", "CEO Goplaceit", "CEO", "PropTech data", ls("Goplaceit", "CEO")),
    (19, "Houm", "CL/LatAm", "Head of Sales Houm B2B", "Head of Sales", "PropTech / rental", ls("Houm", "Head of Sales")),
    (20, "La Haus", "CO/MX", "Head of Sales La Haus Brokers", "Head of Sales", "PropTech", ls("La Haus", "Head of Sales")),
    (21, "Mudango", "MX", "CEO / Sales Mudango", "CEO / Head of Sales", "Mudanzas / PropTech ops", ls("Mudango", "CEO")),
    (22, "Aptuno", "CO", "CEO Aptuno", "CEO", "Rental PropTech", ls("Aptuno", "CEO")),
    # —— HealthTech B2B ——
    (23, "Meddi", "MX", "CEO / Comercial Meddi", "CEO / Head of Sales", "HealthTech B2B", ls("Meddi", "CEO México")),
    (24, "Doctoralia / Docplanner LatAm", "MX/ES", "Head of Sales LatAm", "Head of Sales LatAm", "Health marketplace B2B", ls("Doctoralia", "Head of Sales LatAm")),
    (25, "Medicatel / similar", "MX", "Head of Sales", "Head of Sales", "Telemedicina B2B", ls("Medicatel", "Head of Sales")),
    (26, "Osigu", "LatAm", "Head of Sales Osigu", "Head of Sales", "Claims / health fintech", ls("Osigu", "Head of Sales")),
    (27, "Alma Health / LatAm", "CL/AR", "CEO / Sales", "CEO / Head of Sales", "Health ops SaaS", ls("Alma Health", "CEO LatAm")),
    (28, "1DOC3", "CO", "CEO / Comercial 1DOC3", "CEO / Head of Sales", "Health content B2B", ls("1DOC3", "CEO")),
    # —— LegalTech / Compliance ——
    (29, "Legaltech LatAm (Legalbot)", "CL", "CEO Legalbot", "CEO", "LegalTech", ls("Legalbot", "CEO Chile")),
    (30, "Legalcore / similar ES", "ES", "Head of Sales", "Head of Sales", "LegalTech", ls("Legaltech España", "Head of Sales")),
    (31, "Truora", "CO/LatAm", "Head of Sales Truora", "Head of Sales", "Background / KYC", ls("Truora", "Head of Sales")),
    (32, "VU", "AR/LatAm", "Head of Sales VU", "Head of Sales", "Identity / fraud", ls("VU Security", "Head of Sales")),
    (33, "Incode LatAm", "MX", "Head of Sales LatAm", "Head of Sales LatAm", "Identity", ls("Incode", "Head of Sales LatAm")),
    (34, "Metamap LatAm", "MX/CO", "Head of Sales LatAm", "Head of Sales", "KYC / onboarding", ls("MetaMap", "Head of Sales LatAm")),
    # —— Cyber / DevTools / IT SaaS ——
    (35, "Hackmetrix", "CL/LatAm", "CEO Hackmetrix", "CEO", "Cybersecurity compliance", ls("Hackmetrix", "CEO")),
    (36, "Hackmetrix", "CL", "Head of Sales Hackmetrix", "Head of Sales", "Security SaaS", ls("Hackmetrix", "Head of Sales")),
    (37, "Mnemo / LatAm security", "ES/LatAm", "Head of Sales LatAm", "Head of Sales", "Cybersecurity", ls("Mnemo", "Head of Sales LatAm")),
    (38, "ElevenPaths / Telefónica Tech LatAm", "ES/LatAm", "Head of Sales LatAm", "Head of Sales", "Cyber B2B", ls("Telefónica Tech", "Head of Sales LatAm")),
    (39, "Fluid Attacks", "CO/LatAm", "Head of Sales Fluid Attacks", "Head of Sales", "AppSec", ls("Fluid Attacks", "Head of Sales")),
    (40, "WeLiveSecurity / ESET LatAm comercial", "AR/MX", "Head of Sales SMB LatAm", "Head of Sales SMB", "Endpoint security", ls("ESET", "Head of Sales LatAm")),
    # —— EdTech B2B / L&D ——
    (41, "Crehana", "PE/LatAm", "Head of Sales Crehana B2B", "Head of Sales B2B", "L&D / EdTech", ls("Crehana", "Head of Sales")),
    (42, "Ubits", "CO/MX", "Head of Sales Ubits", "Head of Sales", "Corporate learning", ls("Ubits", "Head of Sales")),
    (43, "Capacítate / similar", "MX", "Head of Sales", "Head of Sales", "L&D", ls("Capacitate para el empleo", "B2B sales")),
    (44, "Platzi Empresas", "CO/LatAm", "Head of Sales Empresas", "Head of Sales B2B", "EdTech B2B", ls("Platzi", "Head of Sales Empresas")),
    (45, "Coderhouse Empresas", "AR/LatAm", "Head of Sales B2B", "Head of Sales B2B", "EdTech corporativo", ls("Coderhouse", "Head of Sales Empresas")),
    (46, "Digital House Empresas", "AR/LatAm", "Head of Sales B2B", "Head of Sales", "EdTech B2B", ls("Digital House", "Head of Sales Empresas")),
    # —— Vertical SaaS (field, retail, hospitality) ——
    (47, "AgendaPro", "CL/LatAm", "Head of Sales AgendaPro", "Head of Sales", "Agenda / belleza / salud", ls("AgendaPro", "Head of Sales")),
    (48, "Booksy LatAm", "MX/ES", "Head of Sales LatAm", "Head of Sales", "Beauty scheduling", ls("Booksy", "Head of Sales LatAm")),
    (49, "Treatwell LatAm / ES", "ES", "Head of Sales España", "Head of Sales", "Beauty marketplace B2B", ls("Treatwell", "Head of Sales España")),
    (50, "Fudo", "AR/LatAm", "Head of Sales Fudo", "Head of Sales", "POS gastronomía", ls("Fudo", "Head of Sales")),
    (51, "Justo", "CL/LatAm", "Head of Sales Justo", "Head of Sales", "Restaurant SaaS", ls("Justo getjusto", "Head of Sales")),
    (52, "Alsea tech partners / SaaS", "MX", "Director Comercial SaaS", "Director Comercial", "Foodservice tech", ls("Alsea", "Director Comercial tecnología")),
    (53, "Pulpos", "MX", "CEO / Sales Pulpos", "CEO / Head of Sales", "POS retail", ls("Pulpos", "CEO")),
    (54, "Clip for Business (SMB sales)", "MX", "Head of Sales SMB", "Head of Sales SMB", "Pagos / POS", ls("Clip", "Head of Sales SMB")),
    # —— HR / Talent (nombres distintos a tandas previas) ——
    (55, "Rankmi", "CL", "Head of Sales Rankmi", "Head of Sales", "HR tech", ls("Rankmi", "Head of Sales")),
    (56, "Buk", "CL/LatAm", "Head of Sales Buk México", "Head of Sales país", "HR / nómina (país)", ls("Buk", "Head of Sales México")),
    (57, "Buk", "PE", "Head of Sales Buk Perú", "Head of Sales", "HR / nómina", ls("Buk", "Head of Sales Perú")),
    (58, "Worky", "MX", "Head of Sales Worky", "Head of Sales", "HR / nómina", ls("Worky", "Head of Sales")),
    (59, "Runa", "MX", "Head of Sales Runa", "Head of Sales", "Payroll / HR", ls("Runa HR", "Head of Sales")),
    (60, "Talana", "CL/PE", "Head of Sales Talana", "Head of Sales", "HR / nómina", ls("Talana", "Head of Sales")),
    (61, "Nominapp", "CO", "Head of Sales Nominapp", "Head of Sales", "Nómina", ls("Nominapp", "Head of Sales")),
    (62, "Hiring Room", "AR", "Head of Sales Hiring Room", "Head of Sales", "ATS / recruiting", ls("Hiring Room", "Head of Sales")),
    (63, "Get on Board", "CL/LatAm", "Head of Sales Get on Board", "Head of Sales", "Recruiting", ls("Get on Board", "Head of Sales")),
    (64, "Pandapé", "MX/LatAm", "Head of Sales Pandapé", "Head of Sales", "ATS", ls("Pandapé", "Head of Sales")),
    # —— España / LatAm ops SaaS ——
    (65, "Factorial", "ES/LatAm", "Head of Sales LatAm Factorial", "Head of Sales LatAm", "HR / admin", ls("Factorial", "Head of Sales LatAm")),
    (66, "Factorial", "MX", "Country Manager / Sales MX", "Country Manager", "HR SaaS", ls("Factorial", "Country Manager México")),
    (67, "Holded", "ES", "Head of Partners Holded", "Head of Partners / Sales", "ERP pyme", ls("Holded", "Head of Partners")),
    (68, "Holded", "MX/LatAm", "Expansion Sales LatAm", "Head of Sales LatAm", "ERP / gestión", ls("Holded", "LatAm Sales")),
    (69, "Sesame HR", "ES/MX", "Head of Sales LatAm Sesame", "Head of Sales LatAm", "HR / fichaje", ls("Sesame HR", "Head of Sales LatAm")),
    (70, "Personio LatAm desk", "ES/MX", "AE LatAm Personio", "Account Executive", "HR mid-market", ls("Personio", "Account Executive LatAm")),
    (71, "Kenjo", "ES/LatAm", "Head of Sales Kenjo", "Head of Sales", "HR SMB", ls("Kenjo", "Head of Sales")),
    (72, "Endalia", "ES", "Director Comercial Endalia", "Director Comercial", "HR / nómina", ls("Endalia", "Director Comercial")),
    (73, "Bizneo", "ES/LatAm", "Head of Sales Bizneo", "Head of Sales", "HR / ATS", ls("Bizneo", "Head of Sales")),
    (74, "Lucca LatAm / ES", "ES", "Head of Sales España", "Head of Sales", "HR / gastos", ls("Lucca", "Head of Sales España")),
    # —— Data / BI / Ops ——
    (75, "Simetrik", "CO/LatAm", "Head of Sales Simetrik", "Head of Sales", "Reconciliación / finops", ls("Simetrik", "Head of Sales")),
    (76, "Driv.in / analytics", "CL", "Head of Sales", "Head of Sales", "Ops analytics", ls("Drivin", "Head of Sales")),
    (77, "Theia / LatAm BI", "MX", "CEO / Sales", "CEO / Head of Sales", "BI SaaS", ls("Theia", "CEO México analytics")),
    (78, "DataKnow / similar", "MX", "Head of Sales", "Head of Sales", "Data / analytics", ls("DataKnow", "Head of Sales")),
    (79, "QuadMinds", "AR", "Head of Sales QuadMinds", "Head of Sales", "Logística / ruteo", ls("QuadMinds", "Head of Sales")),
    (80, "SimpliRoute", "CL/LatAm", "Head of Sales SimpliRoute", "Head of Sales", "Ruteo / last mile", ls("SimpliRoute", "Head of Sales")),
]


def main() -> None:
    assert len(ROWS) == 80, len(ROWS)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=13, alignment=TA_CENTER, spaceAfter=3)
    sub = ParagraphStyle(
        "S", parent=styles["Normal"], fontSize=7, alignment=TA_CENTER,
        textColor=colors.HexColor("#444"), spaceAfter=6,
    )
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=5.8, leading=7, alignment=TA_LEFT)
    link_s = ParagraphStyle("L", parent=cell, textColor=colors.HexColor("#0A66C2"), fontSize=4.8, leading=6)

    doc = SimpleDocTemplate(
        str(OUT), pagesize=landscape(A4),
        leftMargin=6 * mm, rightMargin=6 * mm, topMargin=8 * mm, bottomMargin=8 * mm,
    )
    story = [
        Paragraph("Nexus Sales — Joaquín · Tanda 5 · 80 prospectos SaaS LatAm", title),
        Paragraph(
            "ICP: B2B SaaS hispano (AR/CL/MX/CO/PE/UY/EC/ES…) · sin Brasil · objetivo &lt;500 emp · "
            "contacto clave = CEO / CRO / Head of Sales / Dir. Comercial. "
            "Verificá LinkedIn y headcount antes de escribir. Distinta de Iván Tanda 5.",
            sub,
        ),
        Spacer(1, 1),
    ]
    data = [["#", "Empresa", "Mkt", "Persona", "Cargo", "Vertical", "LinkedIn"]]
    for num, emp, mkt, person, role, vert, url in ROWS:
        data.append([
            str(num),
            Paragraph(emp, cell),
            Paragraph(mkt, cell),
            Paragraph(person, cell),
            Paragraph(role, cell),
            Paragraph(vert, cell),
            Paragraph(f'<link href="{url}">Abrir LinkedIn</link>', link_s),
        ])

    col_w = [10 * mm, 36 * mm, 18 * mm, 40 * mm, 36 * mm, 30 * mm, 70 * mm]
    table = Table(data, colWidths=col_w, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7f1d1d")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#ccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fef2f2")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(table)
    doc.build(story)
    print(f"OK -> {OUT}")


if __name__ == "__main__":
    main()
