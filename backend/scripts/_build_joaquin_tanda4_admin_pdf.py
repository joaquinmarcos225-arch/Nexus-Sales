# -*- coding: utf-8 -*-
"""Joaquin Tanda 4: 50 cargos de VENTAS en SaaS Admin/ERP LatAm (viernes).
Solo CRO / Head of Sales / Dir. Comercial / VP Ventas / Gerente Comercial.
Sin Brasil. Distinta de Ivan T3. Sin CTO/Producto/Finanzas/Ops."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Joaquin_Tanda4_50_Admin_Viernes.pdf"


def li(s: str) -> str:
    return f"https://www.linkedin.com/in/{s}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


ROWS = [
    (1, "Fudo", "AR/LatAm", "Jorge Tabeni", "CRO", "POS / admin gastronomía", li("jorgetabeni")),
    (2, "Fudo", "AR", "Paula Justo", "Country Manager (comercial)", "POS / admin", li("paula-justo")),
    (3, "Siigo", "MX", "Juan Carlos Buitrago Rios", "Commercial Director México", "Contable / admin", li("juan-carlos-buitrago-rios-a3595a48")),
    (4, "Contabilium", "AR", "Ana Belén Conde", "Líder de ventas", "ERP / gestión pyme", li("ana-belen-conde")),
    (5, "Maxxa", "CL", "Cristian Eduardo Zapata", "Jefe Equipo Comercial", "Facturación / pyme", ls("Cristian Zapata", "Maxxa")),
    (6, "Maxxa", "CL", "Head of Sales Maxxa", "Head of Sales", "Facturación / finanzas pyme", ls("Maxxa", "Head of Sales")),
    (7, "Maxxa", "CL", "Federico Navarro", "Head of Growth (revenue)", "Growth / ventas pyme", ls("Federico Navarro", "Maxxa")),
    (8, "Dux Software", "AR", "Head of Sales Dux", "Head of Sales", "Gestión / stock / facturación", ls("Dux Software", "Head of Sales")),
    (9, "Dux Software", "AR", "Sales Manager Dux", "Sales Manager", "Gestión pyme", ls("Dux Software", "Sales Manager")),
    (10, "Bsale", "CL/LatAm", "Head of Sales Bsale", "Head of Sales", "POS / facturación", ls("Bsale", "Head of Sales")),
    (11, "Bsale", "PE", "Country Sales Bsale Perú", "Country Sales / Head Sales", "POS / admin", ls("Bsale", "Head of Sales Perú")),
    (12, "Bsale", "MX", "Head of Sales Bsale México", "Head of Sales", "POS / admin", ls("Bsale", "Head of Sales México")),
    (13, "Tango Software", "AR", "Director Comercial Tango", "Director Comercial", "ERP / gestión", ls("Tango Software", "Director Comercial")),
    (14, "Bejerman", "AR", "Director Comercial Bejerman", "Director Comercial", "ERP / admin", ls("Bejerman", "Director Comercial")),
    (15, "Finnegans", "AR", "Director Comercial Finnegans", "Director Comercial", "ERP / gestión", ls("Finnegans", "Director Comercial")),
    (16, "Xubio", "AR/LatAm", "Head of Sales Xubio", "Head of Sales", "Contable / admin", ls("Xubio", "Head of Sales")),
    (17, "Colppy", "AR", "Head of Sales Colppy", "Head of Sales", "Contable / admin", ls("Colppy", "Head of Sales")),
    (18, "Contagram", "AR", "Head of Sales Contagram", "Head of Sales", "ERP / gestión pyme", ls("Contagram", "Head of Sales")),
    (19, "CENTUM", "AR", "Head of Sales CENTUM", "Head of Sales", "ERP / WMS", ls("CENTUM", "Head of Sales")),
    (20, "Global Software", "AR", "Head of Sales Global Software", "Head of Sales", "Gestión / admin", ls("Global Software", "Head of Sales")),
    (21, "Facturante", "AR", "Head of Sales Facturante", "Head of Sales", "Facturación", ls("Facturante", "Head of Sales")),
    (22, "eRev", "AR", "Head of Sales eRev", "Head of Sales", "Facturación / gestión", ls("eRev", "Head of Sales")),
    (23, "Siesa", "CO", "Head of Sales / Dir. Comercial Siesa", "Director Comercial", "ERP / gestión", ls("Siesa", "Director Comercial")),
    (24, "World Office", "CO", "Head of Sales World Office", "Head of Sales", "Contable / admin", ls("World Office", "Head of Sales")),
    (25, "Loggro", "CO", "Head of Sales Loggro", "Head of Sales", "ERP pyme", ls("Loggro", "Head of Sales")),
    (26, "Qenta", "CO", "Head of Sales Qenta", "Head of Sales", "Contable / facturación", ls("Qenta", "Head of Sales")),
    (27, "Helisa", "CO", "Head of Sales Helisa", "Head of Sales", "Contable / nómina", ls("Helisa", "Head of Sales")),
    (28, "Treinta", "CO", "Head of Sales Treinta", "Head of Sales", "Gestión micro-pyme", ls("Treinta", "Head of Sales")),
    (29, "Alegra", "CO", "Head of Sales Alegra Colombia", "Head of Sales", "Contable / admin", ls("Alegra", "Head of Sales Colombia")),
    (30, "Alegra", "CR", "Director Comercial Alegra CR", "Director Comercial", "Contable / admin", ls("Alegra", "Director Comercial Costa Rica")),
    (31, "Alegra", "PA", "Head of Sales Alegra Panamá", "Head of Sales", "Contable / admin", ls("Alegra", "Head of Sales Panamá")),
    (32, "Alegra", "DO", "Head of Sales Alegra RD", "Head of Sales", "Contable / admin", ls("Alegra", "Head of Sales República Dominicana")),
    (33, "Holded", "ES/LatAm", "Head of Sales Holded LatAm", "Head of Sales LatAm", "ERP / gestión", ls("Holded", "Head of Sales LatAm")),
    (34, "Holded", "ES", "Head of Sales Holded España", "Head of Sales", "ERP / gestión", ls("Holded", "Head of Sales España")),
    (35, "Cegid", "LatAm", "Head of Sales Cegid LatAm", "Head of Sales", "ERP / HCM", ls("Cegid", "Head of Sales LatAm")),
    (36, "Contasimple", "ES", "Head of Sales Contasimple", "Head of Sales", "Facturación / gestión", ls("Contasimple", "Head of Sales")),
    (37, "Billin", "ES", "Head of Sales Billin", "Head of Sales", "Facturación", ls("Billin", "Head of Sales")),
    (38, "Quipu", "ES", "Head of Sales Quipu", "Head of Sales", "Facturación / gestión", ls("Quipu", "Head of Sales")),
    (39, "Stockagile", "ES", "Head of Sales Stockagile", "Head of Sales", "Inventario / admin", ls("Stockagile", "Head of Sales")),
    (40, "P4 / FacturaHQ", "PA", "Head of Sales P4 Software", "Head of Sales", "ERP / facturación", ls("P4 Software", "Head of Sales")),
    (41, "Rapifac", "PE", "Head of Sales Rapifac", "Head of Sales", "ERP / facturación SUNAT", ls("Rapifac", "Head of Sales")),
    (42, "Noumbu", "PE", "Head of Sales Noumbu", "Head of Sales", "ERP pyme", ls("Noumbu", "Head of Sales")),
    (43, "iGEA ERP", "PE", "Head of Sales iGEA", "Head of Sales", "ERP peruano", ls("iGEA ERP", "Head of Sales")),
    (44, "Toteat", "CL", "Head of Sales Toteat", "Head of Sales", "POS gastronomía", ls("Toteat", "Head of Sales")),
    (45, "MISE.cl", "CL", "Head of Sales MISE", "Head of Sales", "POS / admin retail", ls("MISE", "Head of Sales Chile")),
    (46, "SmartRestoBar", "CL", "Head of Sales SmartRestoBar", "Head of Sales", "POS / admin", ls("SmartRestoBar", "Head of Sales")),
    (47, "Pulpos", "MX", "Head of Sales Pulpos", "Head of Sales", "POS / admin retail", ls("Pulpos", "Head of Sales")),
    (48, "Linkaform", "MX", "Head of Sales Linkaform", "Head of Sales", "Admin campo / forms", ls("Linkaform", "Head of Sales")),
    (49, "Factúralo", "MX", "Director Comercial Factúralo", "Director Comercial", "Facturación", ls("FacturaLO", "Director Comercial")),
    (50, "Facturama", "MX", "Head of Sales Facturama", "Head of Sales", "Facturación", ls("Facturama", "Head of Sales")),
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
        Paragraph("Nexus — Joaquín · Tanda 4 (50) · Admin · Solo VENTAS", title),
        Paragraph(
            "Viernes · SaaS admin/ERP/facturación LatAm hispano (sin Brasil). "
            "Solo cargos de ventas/revenue: CRO, Head of Sales, Dir. Comercial, VP Ventas, Gerente Comercial. "
            "Distinta de Iván T3. No CTO / Producto / Finanzas / Ops. Priorizá 1–7 (nombres fuertes).",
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
            Paragraph(f'<link href="{url}">{url}</link>', link_s),
        ])

    col_w = [12 * mm, 32 * mm, 18 * mm, 42 * mm, 40 * mm, 28 * mm, 78 * mm]
    table = Table(data, colWidths=col_w, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#ccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f6fa")]),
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
