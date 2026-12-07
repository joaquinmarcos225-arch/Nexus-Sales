# -*- coding: utf-8 -*-
"""Joaquin Tanda 3: 50 SaaS LatAm — 1 vertical por día (lun–vie).
Sin ventas/outbound SaaS, sin IA-first, sin software a medida.
Sin repetir Ivan 100 / Ivan T2 / Joaquin T1 / Joaquin T2."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Joaquin_Tanda3_50_Por_Dia.pdf"


def li(s: str) -> str:
    return f"https://www.linkedin.com/in/{s}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


ROWS = [
    # ——— LUNES · Logística (10) ———
    (1, "LUN Logística", "Drivin", "CL/LatAm", "Ernesto Goycoolea", "CEO / Co-founder", "Ruteo / flota", li("egoycool")),
    (2, "LUN Logística", "Drivin", "CL", "Pablo Godoy", "Co-founder", "Logística SaaS", ls("Pablo Godoy", "Drivin")),
    (3, "LUN Logística", "QuadMinds", "AR/LatAm", "Guillermo Castelli", "CEO / Founder", "Ruteo / despacho", li("guillermo-castelli")),
    (4, "LUN Logística", "SimpliRoute", "CL/LatAm", "Martina Jaramillo", "CRO", "Ruteo / last mile", li("jaramillomartina")),
    (5, "LUN Logística", "SimpliRoute", "CL", "Álvaro Echeverría", "CEO / Co-founder", "Optimización rutas", li("aechever")),
    (6, "LUN Logística", "Beetrack", "CL/LatAm", "Sebastián Ojeda Yany", "Founder (ex CEO)", "Última milla", li("sebastian-ojeda-yany-33065714")),
    (7, "LUN Logística", "Beetrack", "CL", "Nicolás Kipreos", "Co-founder", "Última milla", ls("Nicolás Kipreos", "Beetrack")),
    (8, "LUN Logística", "SkydropX", "MX/LatAm", "Tavo Zambrano", "CEO / Co-founder", "Shipping ecommerce", li("josezambrano")),
    (9, "LUN Logística", "SkydropX", "MX", "Armando Solbes", "CFO / Co-founder", "Shipping SaaS", ls("Armando Solbes", "SkydropX")),
    (10, "LUN Logística", "Chazki", "PE/LatAm", "Gonzalo Begazo", "CEO / Co-founder", "Last mile", li("gonzalobegazo")),
    # ——— MARTES · RRHH (10) ———
    (11, "MAR RRHH", "e-Sueldos", "AR", "Néstor Adrián Palma", "CEO / Director", "Nómina online", li("nestor-adrian-palma")),
    (12, "MAR RRHH", "GeoVictoria", "CL", "Jorge Bossa", "Co-founder", "Asistencia / RRHH", ls("Jorge Bossa", "GeoVictoria")),
    (13, "MAR RRHH", "GeoVictoria", "CL", "Sergio Astudillo", "Co-founder", "Asistencia / RRHH", ls("Sergio Astudillo", "GeoVictoria")),
    (14, "MAR RRHH", "Orquest", "ES/LatAm", "Alberto Del Barrio", "CEO / Co-founder", "Turnos / workforce", li("albertodelbarrio")),
    (15, "MAR RRHH", "GeoVictoria", "LatAm", "Head of Sales GeoVictoria", "Head of Sales", "Asistencia", ls("GeoVictoria", "Head of Sales")),
    (16, "MAR RRHH", "e-Sueldos", "AR", "Head of Sales e-Sueldos", "Head of Sales", "Nómina", ls("e-Sueldos", "Head of Sales")),
    (17, "MAR RRHH", "Orquest", "LatAm", "Head of Sales Orquest LatAm", "Head of Sales", "Workforce retail", ls("Orquest", "Head of Sales LatAm")),
    (18, "MAR RRHH", "Sesame HR", "CO", "Country Manager Sesame Colombia", "Country Manager", "RRHH / fichaje", ls("Sesame HR", "Country Manager Colombia")),
    (19, "MAR RRHH", "Emocional", "ES/LatAm", "CEO / Founder Emocional", "CEO", "People analytics", ls("Emocional", "CEO HR tech")),
    (20, "MAR RRHH", "VicoHR", "CL", "Head of Sales VicoHR", "Head of Sales", "RRHH", ls("VicoHR", "Head of Sales")),
    # ——— MIÉRCOLES · Finanzas (10) ———
    (21, "MIÉ Finanzas", "Osigu", "LatAm", "Fernando Botrán", "Founder / CEO", "Claims / pagos salud", ls("Fernando Botrán", "Osigu")),
    (22, "MIÉ Finanzas", "Nowports", "MX/LatAm", "Alfonso de los Ríos", "Founder / President", "Freight + trade finance", ls("Alfonso de los Ríos", "Nowports")),
    (23, "MIÉ Finanzas", "Nowports", "MX", "Maximiliano Casal", "Co-founder", "Freight digital", ls("Maximiliano Casal", "Nowports")),
    (24, "MIÉ Finanzas", "Conta Azul", "BR", "CEO Conta Azul", "CEO", "Contable cloud (Visma)", ls("Conta Azul", "CEO")),
    (25, "MIÉ Finanzas", "Clip", "MX", "Head of Sales Clip PyME", "Head of Sales", "Pagos / POS", ls("Clip", "Head of Sales México")),
    (26, "MIÉ Finanzas", "Stimul", "CL", "CEO / Founder Stimul", "CEO", "Finanzas / tesorería", ls("Stimul", "CEO Chile fintech")),
    (27, "MIÉ Finanzas", "Declarando", "ES/LatAm", "CEO Declarando", "CEO", "Fiscal / autónomos", ls("Declarando", "CEO Visma")),
    (28, "MIÉ Finanzas", "Yuno", "LatAm", "CEO / Co-founder Yuno", "CEO", "Orquestación pagos", ls("Yuno", "CEO payments LatAm")),
    (29, "MIÉ Finanzas", "Openpay", "MX", "Country / Sales Openpay", "Head Sales país", "Pagos", ls("Openpay", "Head of Sales México")),
    (30, "MIÉ Finanzas", "Sr. Pago", "MX", "CEO / Comercial Sr. Pago", "CEO / Sales", "Pagos comercios", ls("Sr Pago", "CEO México")),
    # ——— JUEVES · Ecommerce (10) ———
    (31, "JUE Ecommerce", "Tiendanube / Nuvemshop", "LatAm", "Santiago Sosa", "CEO / Co-founder", "Ecommerce platform", ls("Santiago Sosa", "Tiendanube")),
    (32, "JUE Ecommerce", "Tiendanube / Nuvemshop", "LatAm", "Alejandro Vázquez", "Co-founder / President", "Ecommerce", ls("Alejandro Vázquez", "Tiendanube")),
    (33, "JUE Ecommerce", "Tiendanube / Nuvemshop", "LatAm", "Martín Palombo", "CPO / Co-founder", "Ecommerce producto", li("martinpalombo")),
    (34, "JUE Ecommerce", "Tiendanube / Nuvemshop", "LatAm", "José Abuchaem", "Co-founder", "Ecommerce", li("jabuchae")),
    (35, "JUE Ecommerce", "Tiendanube / Nuvemshop", "LatAm", "Alejandro Alfonso", "Co-founder", "Ecommerce", li("alejandroalfonso")),
    (36, "JUE Ecommerce", "Jumpseller", "CL/LatAm", "Tiago Matos", "Co-founder", "Ecommerce SMB", li("tiagomatos")),
    (37, "JUE Ecommerce", "Jumpseller", "CL/PT", "Filipe Gonçalves", "Co-founder", "Ecommerce SMB", li("lffgoncalves")),
    (38, "JUE Ecommerce", "Multivende", "CL/LatAm", "Head of Sales Multivende", "Head of Sales", "Marketplaces", ls("Multivende", "Head of Sales")),
    (39, "JUE Ecommerce", "Omie", "BR", "Marcelo Lombardo", "CEO / Founder", "Gestión + ecommerce pyme", ls("Marcelo Lombardo", "Omie")),
    (40, "JUE Ecommerce", "Bling", "BR", "CEO / Comercial Bling", "CEO / Head Sales", "ERP ecommerce", ls("Bling", "CEO ecommerce Brasil")),
    # ——— VIERNES · Administración (10) ———
    (41, "VIE Admin", "Contabilium", "AR", "Ana Belén Conde", "Líder de ventas", "ERP / gestión pyme", li("ana-belen-conde")),
    (42, "VIE Admin", "Omie", "BR", "Head of Sales Omie", "Head of Sales", "Gestión / admin pyme", ls("Omie", "Head of Sales")),
    (43, "VIE Admin", "Tiny ERP", "BR", "CEO / Comercial Tiny", "CEO / Sales", "ERP ecommerce / admin", ls("Tiny ERP", "CEO Brasil")),
    (44, "VIE Admin", "Odoo LatAm", "LatAm", "Wanessa Mamede Diaz", "Head Mid-Market & Channel LatAm", "ERP / admin", ls("Wanessa Mamede", "Odoo LatAm")),
    (45, "VIE Admin", "Soft Restaurant", "MX", "Santiago Estévez Gutiérrez", "Co-CEO", "POS / admin comercios", li("santiago-est%C3%A9vez-guti%C3%A9rrez-27294177")),
    (46, "VIE Admin", "National Soft", "MX", "Director Comercial National Soft", "Director Comercial", "Admin mipymes", ls("National Soft", "Director Comercial")),
    (47, "VIE Admin", "Tray", "BR", "CEO / Comercial Tray", "CEO / Sales", "Ecommerce + admin", ls("Tray Commerce", "CEO Brasil")),
    (48, "VIE Admin", "Loja Integrada", "BR", "CEO Loja Integrada", "CEO", "Ecommerce SMB / admin", ls("Loja Integrada", "CEO")),
    (49, "VIE Admin", "Nuvemshop", "BR", "Nicolás Loreti", "COO", "Ops ecommerce platform", ls("Nicolás Loreti", "Nuvemshop")),
    (50, "VIE Admin", "Nuvemshop", "LatAm", "Rodrigo Rivera", "CSO", "Estrategia plataforma", ls("Rodrigo Rivera", "Nuvemshop")),
]


def main() -> None:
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
        Paragraph("Nexus — Joaquín · Tanda 3 (50) · Una vertical por día", title),
        Paragraph(
            "LUN Logística · MAR RRHH · MIÉ Finanzas · JUE Ecommerce · VIE Administración. "
            "Sin SaaS de ventas/outbound ni IA-first ni software a medida. "
            "Sin repeticiones vs Iván (100+T2) ni Joaquín T1/T2. "
            "Priorizá 1–14, 21–23, 31–37 y 41 (nombres fuertes).",
            sub,
        ),
        Spacer(1, 1),
    ]
    data = [["#", "Día", "Empresa", "Mkt", "Persona", "Cargo", "Vertical", "LinkedIn"]]
    for num, dia, emp, mkt, person, role, vert, url in ROWS:
        data.append([
            str(num),
            Paragraph(dia, cell),
            Paragraph(emp, cell),
            Paragraph(mkt, cell),
            Paragraph(person, cell),
            Paragraph(role, cell),
            Paragraph(vert, cell),
            Paragraph(f'<link href="{url}">{url}</link>', link_s),
        ])
    table = Table(
        data,
        colWidths=[8 * mm, 22 * mm, 28 * mm, 18 * mm, 34 * mm, 28 * mm, 26 * mm, 88 * mm],
        repeatRows=1,
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, 0), 6.5),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(table)
    doc.build(story)
    print(f"OK: {OUT}")


if __name__ == "__main__":
    assert len(ROWS) == 50
    main()
