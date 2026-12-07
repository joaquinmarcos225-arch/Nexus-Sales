# -*- coding: utf-8 -*-
"""Ivan Tanda 3: 50 cargos de VENTAS en SaaS Admin/ERP LatAm (viernes).
Solo CRO / Head of Sales / Dir. Comercial / VP Ventas / Gerente Comercial.
Sin Brasil. Sin CTO/Producto/Finanzas/Ops."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Ivan_Tanda3_50_Admin_Viernes.pdf"


def li(s: str) -> str:
    return f"https://www.linkedin.com/in/{s}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


# Persona = nombre real O el cargo de ventas a buscar en LI
ROWS = [
    (1, "Bind ERP", "MX", "Fernando Muñoz Roldan", "Head of Sales", "ERP / admin", li("ferignamuro")),
    (2, "Odoo LatAm", "MX/LatAm", "Diego Contreras", "Head of Direct Sales", "ERP / admin", li("diegocohz")),
    (3, "Alegra", "LatAm", "Diego Ávila Rincón", "Head of Global Sales", "Contable / admin", li("diegoavilarincon")),
    (4, "Siigo", "LatAm", "John Jairo Mejia", "VP of Direct Sales LatAm", "Contable / admin", li("john-jairo-mejia-5b7abb111")),
    (5, "Siigo", "CO", "Jarbin Rodriguez", "Director Comercial", "Contable / admin", li("jarbin-rodriguez-2425ab127")),
    (6, "Siigo", "CO", "Diana Moncada", "Gerente Comercial", "Contable / admin", li("diana-moncada-6aa8a549")),
    (7, "Soft Restaurant", "MX", "Guillermo Mantilla Guzmán", "Director Comercial", "POS / admin", ls("Guillermo Mantilla", "Soft Restaurant")),
    (8, "Softland Colombia", "CO", "Hugo Vallejo Pedraza", "Director Comercial", "ERP / admin", li("hvallejo1976")),
    (9, "Softland Colombia", "CO", "Luz Nerly Pescador Arias", "Directora Comercial", "ERP / RRHH Softland", li("luznerlypescador")),
    (10, "Nubox", "CL", "Rossella Sayago", "Director of Revenue", "Contable / nómina", li("rossella-sayago-841a30a5")),
    (11, "Contable", "CL", "Nadia Donoso Vera", "CCO / Chief Commercial", "Contable / admin", ls("Nadia Donoso", "Contable")),
    (12, "Softland Chile", "CL", "Patricio León Figueroa", "Dir. Comercial pyme", "ERP / admin", ls("Patricio León", "Softland Chile")),
    (13, "Softland Argentina", "AR", "Carolina Moreira", "Gerente Comercial", "ERP / admin", ls("Carolina Moreira", "Softland")),
    (14, "Buenos Aires Software", "AR", "Yamila Canceco", "Gerente Comercial", "Gestión / admin", ls("Yamila Canceco", "Buenos Aires Software")),
    (15, "Siigo", "LatAm", "Federico Hornes", "VP Account Mgmt & Partners", "Contable / revenue", li("federicohornes")),
    (16, "Defontana", "CL", "Head of Sales Defontana Perú", "Head of Sales", "ERP / admin", ls("Defontana", "Head of Sales Perú")),
    (17, "Defontana", "MX", "Head of Sales Defontana México", "Head of Sales", "ERP / admin", ls("Defontana", "Head of Sales México")),
    (18, "Alegra", "MX", "Head of Sales Alegra México", "Head of Sales", "Contable / admin", ls("Alegra", "Head of Sales México")),
    (19, "Alegra", "PE", "Head of Sales Alegra Perú", "Head of Sales", "Contable / admin", ls("Alegra", "Head of Sales Perú")),
    (20, "Alegra", "AR", "Head of Sales Alegra Argentina", "Head of Sales", "Contable / admin", ls("Alegra", "Head of Sales Argentina")),
    (21, "Siigo", "PE", "Director Comercial Siigo Perú", "Director Comercial", "Contable / admin", ls("Siigo", "Director Comercial Perú")),
    (22, "Siigo", "EC", "Director Comercial Siigo Ecuador", "Director Comercial", "Contable / admin", ls("Siigo", "Director Comercial Ecuador")),
    (23, "Siigo", "CL", "Director Comercial Siigo Chile", "Director Comercial", "Contable / admin", ls("Siigo", "Director Comercial Chile")),
    (24, "Siigo", "UY", "Director Comercial Siigo Uruguay", "Director Comercial", "Contable / admin", ls("Siigo", "Director Comercial Uruguay")),
    (25, "Siigo Aspel", "MX", "Director Comercial canal Aspel", "Director Comercial canal", "Contable / admin", ls("Siigo Aspel", "Director Comercial")),
    (26, "Bind ERP", "MX", "Sales Manager Bind ERP", "Sales Manager", "ERP / admin", ls("Bind ERP", "Sales Manager")),
    (27, "Contalink", "MX", "Head of Sales Contalink", "Head of Sales", "Contable despachos", ls("Contalink", "Head of Sales")),
    (28, "ClickBalance", "MX", "Head of Sales ClickBalance", "Head of Sales", "ERP / contable", ls("ClickBalance", "Head of Sales")),
    (29, "Factura.com", "MX", "Head of Sales Factura.com", "Head of Sales", "Facturación", ls("Factura.com", "Head of Sales")),
    (30, "Facturify", "MX", "Head of Sales Facturify", "Head of Sales", "Facturación", ls("Facturify", "Head of Sales")),
    (31, "Microsip", "MX", "Gerente Comercial Microsip", "Gerente Comercial", "ERP pyme", ls("Microsip", "Gerente Comercial")),
    (32, "CONTPAQi", "MX", "Gerente Comercial canal CONTPAQi", "Gerente Comercial canal", "Contable / admin", ls("CONTPAQi", "Gerente Comercial")),
    (33, "National Soft", "MX", "Director Comercial National Soft", "Director Comercial", "Admin mipymes", ls("National Soft", "Director Comercial")),
    (34, "Soft Restaurant", "MX", "Head of Sales Soft Restaurant", "Head of Sales", "POS / admin", ls("Soft Restaurant", "Head of Sales")),
    (35, "Odoo", "CL", "Head of Sales Odoo Chile", "Head of Sales", "ERP / admin", ls("Odoo", "Head of Sales Chile")),
    (36, "Odoo", "CO", "Head of Sales Odoo Colombia", "Head of Sales", "ERP / admin", ls("Odoo", "Head of Sales Colombia")),
    (37, "Odoo", "PE", "Head of Sales Odoo Perú", "Head of Sales", "ERP / admin", ls("Odoo", "Head of Sales Perú")),
    (38, "Odoo", "AR", "Head of Sales Odoo Argentina", "Head of Sales", "ERP / admin", ls("Odoo", "Head of Sales Argentina")),
    (39, "Softland", "MX", "Director Comercial Softland MX", "Director Comercial", "ERP / admin", ls("Softland México", "Director Comercial")),
    (40, "Softland", "CR", "Director Comercial Softland CR", "Director Comercial", "ERP / admin", ls("Softland Costa Rica", "Director Comercial")),
    (41, "Softland", "UY", "Director Comercial Softland UY", "Director Comercial", "ERP / admin", ls("Softland Uruguay", "Director Comercial")),
    (42, "Softland", "PE", "Director Comercial Softland / Ofisis", "Director Comercial", "ERP / admin", ls("Softland Perú", "Director Comercial")),
    (43, "Laudus", "CL", "Head of Sales Laudus", "Head of Sales", "Contable / admin", ls("Laudus", "Head of Sales")),
    (44, "Transtecnia", "CL", "Head of Sales Transtecnia", "Head of Sales", "Contable / admin", ls("Transtecnia", "Head of Sales")),
    (45, "KAME ERP", "CL", "Head of Sales KAME", "Head of Sales", "ERP pyme", ls("KAME ERP", "Head of Sales")),
    (46, "OBUMA", "CL", "Head of Sales OBUMA", "Head of Sales", "Facturación / gestión", ls("OBUMA", "Head of Sales")),
    (47, "Bitec", "CL", "Head of Sales Bitec", "Head of Sales", "Gestión / admin", ls("Bitec Software", "Head of Sales")),
    (48, "UWIGO", "CL", "Head of Sales UWIGO", "Head of Sales", "Contable estudios", ls("UWIGO", "Head of Sales")),
    (49, "Haulmer", "CL", "Head of Sales Haulmer", "Head of Sales", "Facturación pyme", ls("Haulmer", "Head of Sales")),
    (50, "Duemint", "CL", "Head of Sales Duemint", "Head of Sales", "CxC / tesorería", ls("Duemint", "Head of Sales")),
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
        Paragraph("Nexus — Iván · Tanda 3 (50) · Admin · Solo VENTAS", title),
        Paragraph(
            "Viernes · SaaS admin/ERP/facturación LatAm hispano (sin Brasil). "
            "Solo cargos de ventas/revenue: CRO, Head of Sales, Dir. Comercial, VP Ventas, Gerente Comercial. "
            "No CTO / Producto / Finanzas / Ops. Priorizá 1–15 (nombres fuertes).",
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
