# -*- coding: utf-8 -*-
"""Iván Tanda 5: 80 SaaS LatAm hispano (sin Brasil) — contacto comercial clave.
ICP Nexus: B2B SaaS <~500 emp con equipo de ventas outbound. ES OK.
Lista distinta de Joaquín Tanda 5."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Ivan_Tanda5_80_SaaS_LatAm.pdf"


def li(s: str) -> str:
    return f"https://www.linkedin.com/in/{s}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


ROWS = [
    # —— Fintech / Payments B2B ——
    (1, "Pomelo", "AR/LatAm", "Gastón Irigoyen", "CEO", "Cards / banking infra", li("gastonirigoyen")),
    (2, "Pomelo", "AR/LatAm", "Juan Fantoni", "CCO", "Cards B2B", li("juanfantoni")),
    (3, "Kushki", "EC/LatAm", "Aron Schwarzkopf", "CEO", "Pagos LatAm", li("aronschwarzkopf")),
    (4, "Kushki", "LatAm", "Jaime Domingo", "CRO", "Pagos / revenue", li("jaime-domingo-16084a")),
    (5, "Fintoc", "CL/MX", "Cristóbal Griffero", "CEO", "Open finance", li("griffero")),
    (6, "Fintoc", "CL", "Head of Sales Fintoc", "Head of Sales", "Pagos / bank linking", ls("Fintoc", "Head of Sales")),
    (7, "Belvo", "MX/LatAm", "Uri Tintore", "Co-CEO", "Open finance", li("uritintore")),
    (8, "Belvo", "MX", "Pablo Viguera", "Co-CEO", "Open finance", li("viguerapablo")),
    (9, "Conekta", "MX", "Héctor Cárdenas", "CEO", "Pagos", li("cardenashector")),
    (10, "Conekta", "MX", "Head of Sales Conekta", "Head of Sales", "Pagos SMB/mid", ls("Conekta", "Head of Sales")),
    (11, "Rebill", "AR/LatAm", "Nahuel Candia", "CEO", "Billing / suscripciones", li("nahuelcandia")),
    (12, "Rebill", "AR", "Francisco Andrés León", "CSO / Co-founder", "Revenue / sales", li("francisco-andres-leon")),
    (13, "Toku", "CL/MX", "Cristina Etcheberry", "CEO", "Cobranza / recurring", li("cristina-etcheberry-toku")),
    (14, "Toku", "MX", "Francisca Noguera", "VP Ventas / Co-founder", "Cobranza", ls("Francisca Noguera", "Toku")),
    (15, "Clara", "MX/CO", "Gerry Giacomán", "CEO", "Corporate cards", li("gerrygiacoman")),
    (16, "Clara", "MX", "Head of Sales Clara MX", "Head of Sales", "Spend management", ls("Clara", "Head of Sales México")),
    (17, "Cumplo", "CL/MX/PE", "Gonzalo Kirberg", "CEO", "Financiamiento pyme", li("gonzalo-kirberg-267577")),
    (18, "Xepelin", "CL/MX", "Sebastián Kreis", "CEO", "Working capital", li("sebastiankreis")),
    (19, "Xepelin", "MX", "Head of Sales Xepelin MX", "Head of Sales", "Fintech B2B", ls("Xepelin", "Head of Sales México")),
    (20, "Koywe", "CL/LatAm", "Ignacio Detmer", "Co-founder", "Cripto pagos B2B", li("ignaciodetmer")),
    # —— ERP / Admin / Contable (nombres distintos a T3) ——
    (21, "Contabilium", "AR", "Leandro Halfon", "CEO", "ERP / gestión", li("leandro-halfon")),
    (22, "Xubio", "AR/LatAm", "Guillermo Filia", "CEO", "Contable cloud", li("gfilia")),
    (23, "Colppy", "AR", "Juan Ignacio Onetto", "CEO", "Contable", li("jonetto")),
    (24, "Finnegans", "AR", "Blas Briceño", "CEO", "ERP", li("blasbriceno")),
    (25, "Nubox", "CL", "Carolina Samsing", "CEO", "Contable / nómina", ls("Carolina Samsing", "Nubox")),
    (26, "Defontana", "CL", "Diego González", "CEO", "ERP", li("diego-gonzalez-9b74b222")),
    (27, "Laudus", "CL", "Juan Pablo Quintana", "CEO", "Contable", li("juan-pablo-quintana")),
    (28, "Bsale", "CL/PE/MX", "Gustavo Montero", "CEO", "POS / facturación", li("gustavo-montero-44287386")),
    (29, "Bind ERP", "MX", "Alejandro Bonilla", "Founder", "ERP", li("alejandrobonillagarza")),
    (30, "ContaDIGITAL", "MX", "Edgar Navarro Gutiérrez", "CEO", "Contable", li("edgar-navarro-guti%C3%A9rrez-524b6629")),
    (31, "Facturama", "MX", "CEO / Comercial Facturama", "CEO / Head of Sales", "Facturación CFDI", ls("Facturama", "CEO")),
    (32, "Factúralo", "MX", "Director Comercial", "Director Comercial", "Facturación", ls("FacturaLO", "Director Comercial")),
    (33, "Alegra", "CO/LatAm", "Head of Sales Alegra MX", "Head of Sales país", "Contable (país)", ls("Alegra", "Head of Sales México")),
    (34, "Loggro", "CO", "Head of Sales Loggro", "Head of Sales", "ERP pyme", ls("Loggro", "Head of Sales")),
    (35, "Qenta", "CO", "Head of Sales Qenta", "Head of Sales", "Contable", ls("Qenta", "Head of Sales")),
    (36, "World Office", "CO", "Gerente Comercial", "Gerente Comercial", "Contable", ls("World Office", "Gerente Comercial")),
    (37, "Helisa", "CO", "Gerente Comercial Helisa", "Gerente Comercial", "Contable / nómina", ls("Helisa", "Gerente Comercial")),
    (38, "Rapifac", "PE", "Head of Sales Rapifac", "Head of Sales", "Facturación SUNAT", ls("Rapifac", "Head of Sales")),
    (39, "Noumbu", "PE", "Head of Sales Noumbu", "Head of Sales", "ERP pyme", ls("Noumbu", "Head of Sales")),
    (40, "Memory (Siigo UY)", "UY", "Roni Lieberman", "Founder / CEO", "Contable UY", ls("Roni Lieberman", "Memory")),
    # —— Logistics / Supply ——
    (41, "Moova", "AR/LatAm", "Antonio Migliore", "CEO", "Last mile", li("antonio-tony-migliore")),
    (42, "Moova", "AR", "Marcos Detry", "Co-founder", "Logística", ls("Marcos Detry", "Moova")),
    (43, "Envíame", "CL/LatAm", "Nicolás Justiniano", "CRO / Co-founder", "Shipping", li("nicol%C3%A1s-justiniano-jaque-40440733")),
    (44, "Envíame", "CL", "Diego Díaz Valenzuela", "Dir. Ventas LATAM", "Shipping", li("diego-d%C3%ADaz-valenzuela-45a7aa195")),
    (45, "SkydropX", "MX", "Tavo Zambrano", "CEO", "Shipping ecommerce", li("josezambrano")),
    (46, "Chazki", "PE/LatAm", "Gonzalo Begazo", "CEO", "Last mile", li("gonzalobegazo")),
    (47, "Beetrack", "CL", "Sebastián Ojeda Yany", "Founder", "Última milla", li("sebastian-ojeda-yany-33065714")),
    (48, "Nowports", "MX/LatAm", "Alfonso de los Ríos", "Founder / President", "Freight digital", ls("Alfonso de los Ríos", "Nowports")),
    (49, "Wherex", "CL/LatAm", "Juan Carlos Hurtado", "CEO", "Procurement B2B", ls("Juan Carlos Hurtado", "Wherex")),
    (50, "Riqra", "PE/LatAm", "Jaime Chiarella", "CEO", "B2B marketplace", li("jaimechiarella")),
    # —— Ecommerce tools (hispano) ——
    (51, "Tiendanube", "AR/LatAm", "Santiago Sosa", "CEO", "Ecommerce platform", ls("Santiago Sosa", "Tiendanube")),
    (52, "Tiendanube", "AR", "Head of Sales Partners", "Head of Sales / Partners", "Ecommerce B2B", ls("Tiendanube", "Head of Sales")),
    (53, "Jumpseller", "CL/LatAm", "Tiago Matos", "Co-founder", "Ecommerce SMB", li("tiagomatos")),
    (54, "Multivende", "CL/LatAm", "Matías Barahona", "CEO", "Marketplaces", li("mibaraho")),
    (55, "Multivende", "LatAm", "Delphine Larvoire", "CRO", "Marketplaces", li("delphine-larvoire")),
    (56, "Envíopack", "AR/MX", "Nur Malek Pascha", "CEO", "Fulfillment (verificar size)", li("nurmalekpascha")),
    (57, "Easyvendor", "EC/LatAm", "Diego Maldonado", "CEO", "Field sales / preventa", li("diego-maldonado-2a026a109")),
    (58, "Vendetu / similar MX", "MX", "CEO / Sales", "CEO / Head of Sales", "Ecommerce SMB", ls("Vende Tú", "CEO México")),
    # —— HR / Workforce (Iván focus) ——
    (59, "GeoVictoria", "CL/LatAm", "Rodrigo Lewit", "Founder", "Asistencia", ls("Rodrigo Lewit", "GeoVictoria")),
    (60, "GeoVictoria", "CL", "Francisca Astudillo", "CEO", "Asistencia / RRHH", li("francisca-astudillo-bessi-200b2432")),
    (61, "Rex+", "CL/PE", "Andrés Gómez", "CEO", "HR / nómina", li("andr%C3%A9s-ignacio-g%C3%B3mez-l%C3%B3pez-139a1236")),
    (62, "VicoHR", "CL", "Manuel Cas", "CEO", "HR tech", li("manuel-cas-0343ba9b")),
    (63, "Lenox HR", "AR", "Augusto Makar", "Director Comercial", "HR", li("augustomakar")),
    (64, "Humand", "AR/LatAm", "Nicolas Benenzon", "CEO", "Internal comms / HR", li("benenzon")),
    (65, "e-Sueldos", "AR", "Néstor Adrián Palma", "CEO", "Nómina", li("nestor-adrian-palma")),
    (66, "Orquest", "ES/LatAm", "Alberto Del Barrio", "CEO", "Workforce / turnos", li("albertodelbarrio")),
    (67, "TADÁ", "MX", "Mauricio Vazquez", "CEO", "HR / beneficios", li("mauricio-vazquez")),
    (68, "Fortia", "MX", "Ponciano Betancourt", "Director General", "HR / nómina", li("ponciano-betancourt")),
    # —— España fintech / SaaS B2B ——
    (69, "Holded", "ES", "Bernat Ripoll", "Co-CEO", "ERP pyme", li("ripollbernat")),
    (70, "Holded", "ES", "Javi Fondevila", "Co-CEO", "ERP pyme", li("javifondevila")),
    (71, "Quipu", "ES", "Head of Sales Quipu", "Head of Sales", "Facturación", ls("Quipu", "Head of Sales")),
    (72, "Billin", "ES", "Head of Sales Billin", "Head of Sales", "Facturación", ls("Billin", "Head of Sales")),
    (73, "Contasimple", "ES", "Head of Sales Contasimple", "Head of Sales", "Gestión / facturación", ls("Contasimple", "Head of Sales")),
    (74, "Stockagile", "ES", "Head of Sales Stockagile", "Head of Sales", "Inventario", ls("Stockagile", "Head of Sales")),
    (75, "Declarando", "ES", "CEO Declarando", "CEO", "Fiscal autónomos", ls("Declarando", "CEO")),
    (76, "Cobee", "ES/MX", "Head of Sales LatAm Cobee", "Head of Sales LatAm", "Beneficios flexibles", ls("Cobee", "Head of Sales LatAm")),
    (77, "Payflow", "ES/MX", "Head of Sales LatAm Payflow", "Head of Sales", "Salary advance", ls("Payflow", "Head of Sales LatAm")),
    (78, "Capchase LatAm desk", "ES/LatAm", "AE LatAm", "Account Executive", "SaaS financing", ls("Capchase", "Account Executive LatAm")),
    (79, "Unnax", "ES/LatAm", "Head of Sales LatAm", "Head of Sales", "Open banking / pagos", ls("Unnax", "Head of Sales LatAm")),
    (80, "Verse / Bizum B2B partners", "ES", "Head of Sales B2B", "Head of Sales B2B", "Pagos", ls("Bizum", "Head of Sales empresas")),
]


def main() -> None:
    assert len(ROWS) == 80, len(ROWS)
    # Hard exclude Brazil keywords in mercado/empresa
    for row in ROWS:
        emp, mkt = str(row[1]).lower(), str(row[2]).lower()
        assert "brasil" not in emp and "brasil" not in mkt, row
        assert mkt not in ("br",) and not mkt.endswith("/br") and "/br/" not in f"/{mkt}/"
        assert " br" not in f" {mkt} " and not mkt.startswith("br/")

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
        Paragraph("Nexus Sales — Iván · Tanda 5 · 80 prospectos SaaS LatAm", title),
        Paragraph(
            "ICP: B2B SaaS hispano (AR/CL/MX/CO/PE/UY/EC/ES…) · sin Brasil · objetivo &lt;500 emp · "
            "contacto clave = CEO / CRO / Head of Sales / Dir. Comercial. "
            "Verificá LinkedIn y headcount antes de escribir. Distinta de Joaquín Tanda 5.",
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
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#ccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eff6ff")]),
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
