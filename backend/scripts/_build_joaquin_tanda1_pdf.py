# -*- coding: utf-8 -*-
"""PDF: 50 prospectos SaaS LatAm para Joaquin (sin repeticiones vs PDF Ivan)."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Joaquin_Tanda1_50_SaaS_LatAm.pdf"


def li(slug: str) -> str:
    return f"https://www.linkedin.com/in/{slug}"


def li_search(name: str, company: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {company}')}"


# Ninguno en PDF Ivan (tandas 1+2)
ROWS = [
    (1, "ContaDIGITAL", "MX", "Edgar Navarro Gutiérrez", "CEO", li("edgar-navarro-guti%C3%A9rrez-524b6629")),
    (2, "Colppy", "AR", "Juan Ignacio Onetto", "CEO / Co-founder", li("jonetto")),
    (3, "Bind ERP", "MX", "Alejandro Bonilla", "Founder", li("alejandrobonillagarza")),
    (4, "SUMA SaaS", "LatAm", "Matt Cole", "CEO grupo Nubox/Bind/Colppy", li("matthewecole")),
    (5, "Contalink", "MX", "Eduardo Williams", "CEO", li("eduardowilliams")),
    (6, "Facturama", "MX", "Humberto Ramírez", "CEO MX", li("humberto-ramirez-9a709324")),
    (7, "Facturama", "MX", "Martín Arochi", "Co-founder", li_search("Martín Arochi", "Facturama")),
    (8, "Mifiel", "MX", "Genaro Madrid", "Founder / CTO", li("genaromadrid")),
    (9, "Mifiel", "MX", "Tomas Alvarez Melis", "Co-founder / Strategy", li("tomasalvarezme")),
    (10, "Linkaform", "MX", "José Patricio Villarreal", "CEO", li_search("José Patricio Villarreal", "Linkaform")),
    (11, "Pulpos", "MX", "Frank Martin", "Co-founder", li("frankmartinb")),
    (12, "Pulpos", "MX", "Franco Silvetti", "Co-founder", li_search("Franco Silvetti", "Pulpos")),
    (13, "Pulpos", "MX", "Lucas Cortés", "Co-founder & CPO", li_search("Lucas Cortés", "Pulpos")),
    (14, "Pulpos", "MX", "Gabriel Fernández", "Chief Growth Officer", li_search("Gabriel Fernández", "Pulpos")),
    (15, "Toteat", "CL/LatAm", "Hugo Ovando", "CEO", li_search("Hugo Ovando", "Toteat")),
    (16, "Toteat", "CL", "Arístides Benavente", "Co-founder", li_search("Arístides Benavente", "Toteat")),
    (17, "Toteat", "CL", "Sebastián Segura", "Co-founder", li_search("Sebastián Segura", "Toteat")),
    (18, "Fudo", "AR/LatAm", "Justo José Ferraro", "CEO", li("justo-jos%C3%A9-ferraro-5692877")),
    (19, "Fudo", "AR/LatAm", "Juan Manuel Cuello", "CTO / Co-founder", li("juanmacuello")),
    (20, "MISE.cl", "CL", "Sergio Meneses", "Founder & CEO", li("sergio-meneses")),
    (21, "SmartRestoBar", "CL", "Carlos Barreto", "CEO / Founder", li("carlosmazzu")),
    (22, "Vixonic", "CL/LatAm", "Javier Loyola", "CEO", li("javierloyola")),
    (23, "Bsale", "CL/PE/MX", "María Elvira Montero", "Co-founder", li("elvira-montero-prieto")),
    (24, "Xepelin", "CL/MX", "Sebastián Kreis", "CEO / Co-founder", li("sebastiankreis")),
    (25, "Xepelin", "CL/MX", "Nicolas de Camino", "Co-founder / Exec Chairman", li("nicolas-de-camino")),
    (26, "Xepelin", "CL/MX", "Guillermo Molina", "COO / Co-founder", li("guillermo-molina-carvallo-99b60084")),
    (27, "Xepelin", "CL/MX", "Nicole Neuenschwander", "Revenue Director", li("nicole-neuenschwander-9aa72a91")),
    (28, "Chiper", "CO/LatAm", "José Jair Bonilla", "CEO", li("josejairbonillasmith")),
    (29, "Memory", "UY", "Roni Lieberman", "Founder / CEO Memory", li_search("Roni Lieberman", "Memory Uruguay")),
    (30, "Foodology", "CO/LatAm", "Daniela Izquierdo", "Co-founder", li("daniela-izquierdo-a21ba990")),
    (31, "Foodology", "CO", "Juan Guillermo Azuero", "Co-founder", li_search("Juan Guillermo Azuero", "Foodology")),
    (32, "Mudafy", "AR/MX", "Franco Forte", "CEO", li("fortefranco")),
    (33, "LaHaus", "CO/MX", "Jerónimo Uribe", "CEO / Founder", li("jeronimouribe")),
    (34, "Houm", "CL/LatAm", "Benjamín Labra", "CEO (~470: border)", li_search("Benjamín Labra", "Houm")),
    (35, "Houm", "CL/LatAm", "Nicolás Knockaert", "COO / Co-founder", li_search("Nicolás Knockaert", "Houm")),
    (36, "Examedi", "CL/MX", "Felipe Flores", "CEO / Co-founder", li_search("Felipe Flores", "Examedi")),
    (37, "Examedi", "CL", "Andrés Kemeny", "CTO / Co-founder", li_search("Andrés Kemeny", "Examedi")),
    (38, "Examedi", "CL", "Juan Pablo Zepeda", "Co-founder", li_search("Juan Pablo Zepeda", "Examedi")),
    (39, "Envíopack", "AR/MX", "Nur Malek Pascha", "CEO (check ~550)", li("nurmalekpascha")),
    (40, "Humand", "LatAm", "Nicolas Benenzon", "CEO (check ~500+)", li("benenzon")),
    (41, "Humand", "LatAm", "Geronimo Maspero", "Co-founder", li("geronimomaspero")),
    (42, "Billpocket", "MX", "Alex Herrera", "Director Comercial", li_search("Alex Herrera", "Billpocket")),
    (43, "Nubox", "CL", "Olga Araujo", "Sales Manager", li_search("Olga Araujo", "Nubox")),
    (44, "Nubox", "CL", "Felipe Jara", "Sales Manager", li_search("Felipe Jara", "Nubox")),
    (45, "Cypro / Gour-net", "CL", "Juan Pablo Bustamante", "Co-founder", li("juan-pablo-bustamante-8a466b169")),
    (46, "BullWeb Chile", "CL", "Francisco Arias", "Founder", li("francisco-arias-705589166")),
    (47, "Paybook", "MX", "Eduardo Muñoz", "VP Ops LatAm", li_search("Eduardo Muñoz", "Paybook")),
    (48, "Aspel", "MX", "Esteban Téllez García", "Comercial / partners", li_search("Esteban Téllez", "Aspel")),
    (49, "Cumplo", "CL", "Nicolás Shea", "Founder / Chairman", li_search("Nicolás Shea", "Cumplo")),
    (50, "Gaxu", "CL", "CEO / Head of Sales Gaxu", "CEO / Comercial (Rex group)", li_search("Gaxu Chile", "CEO")),
]


def main() -> None:
    styles = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=15, alignment=TA_CENTER, spaceAfter=4)
    sub = ParagraphStyle(
        "S",
        parent=styles["Normal"],
        fontSize=8,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#444"),
        spaceAfter=8,
    )
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=6.5, leading=8, alignment=TA_LEFT)
    link_s = ParagraphStyle("L", parent=cell, textColor=colors.HexColor("#0A66C2"), fontSize=5.5, leading=7)

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=landscape(A4),
        leftMargin=8 * mm,
        rightMargin=8 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
    )
    story = [
        Paragraph("Nexus Sales — Joaquín · Tanda 1 (50) SaaS LatAm", title),
        Paragraph(
            "CEO o comercial alto · B2B SaaS · LatAm · objetivo &lt;500 · no outbound-AI tipo Nexus. "
            "Sin repeticiones vs PDF de Iván (tandas 1+2). Verificá LinkedIn antes de escribir. "
            "Filas 34–35 / 39–41: chequear headcount.",
            sub,
        ),
        Spacer(1, 3),
    ]
    data = [["#", "Empresa", "Mercado", "Persona", "Cargo", "LinkedIn"]]
    for num, emp, mkt, person, role, url in ROWS:
        data.append(
            [
                str(num),
                Paragraph(emp, cell),
                Paragraph(mkt, cell),
                Paragraph(person, cell),
                Paragraph(role, cell),
                Paragraph(f'<link href="{url}">{url}</link>', link_s),
            ]
        )
    table = Table(data, colWidths=[12 * mm, 40 * mm, 28 * mm, 45 * mm, 42 * mm, 100 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    print(f"OK: {OUT}")


if __name__ == "__main__":
    main()
