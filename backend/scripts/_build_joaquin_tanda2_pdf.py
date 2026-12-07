# -*- coding: utf-8 -*-
"""Joaquin Tanda 2: 50 SaaS finanzas/RRHH LatAm — nombres reales; sin Ivan 100/T2 ni Joaquin T1."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Joaquin_Tanda2_50_Finanzas_RRHH.pdf"


def li(s: str) -> str:
    return f"https://www.linkedin.com/in/{s}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


ROWS = [
    (1, "Alegra", "CO/LatAm", "Jorge Soto", "CEO / Co-founder", "Contable cloud", ls("Jorge Soto", "Alegra")),
    (2, "Alegra", "DO", "Manuel Vilchez", "Director General RD", "Contable / facturación", ls("Manuel Vilchez", "Alegra")),
    (3, "Alegra", "CR", "Miguel Hervas", "Director General CR", "Contable", ls("Miguel Hervas", "Alegra")),
    (4, "Alegra", "CO", "Andrés Torres", "Dir. Innovación tributaria", "Contable / compliance", ls("Andrés Torres", "Alegra")),
    (5, "Siigo", "CO/LatAm", "Juan Camilo Gonzalez", "Director Comercial LatAm", "Contable / facturación", li("juan-camilo-gonzalez")),
    (6, "Siigo", "CO", "Diego Mauricio Bohorquez", "Commercial Manager", "Contable", li("diegobohorquez43")),
    (7, "Aleluya", "CO", "Juan Felipe Rodríguez Cuervo", "CTO / Co-founder", "Nómina", ls("Juan Felipe Rodríguez", "Aleluya")),
    (8, "Treinta", "CO/LatAm", "Lluís Cañadell", "CEO / Co-founder", "Gestión micro-pyme", li("lluiscanadell")),
    (9, "Treinta", "CO/LatAm", "Men Hei Lou", "Co-founder", "Gestión micro-pyme", ls("Men Hei Lou", "Treinta")),
    (10, "Redarbor", "LatAm", "David González Castro", "Founder / CEO", "HR Tech / empleo", li("david-gonz%C3%A1lez-castro")),
    (11, "OCC / Redarbor", "MX", "Ricardo Rodarte", "CEO México (ex OCC)", "Empleo / recruiting", li("richrodarte")),
    (12, "OCC Mundial", "MX", "José Manuel Álvarez", "Fundador", "Empleo / recruiting", ls("José Manuel Álvarez", "OCC Mundial")),
    (13, "Mandü (Visma)", "PE", "Sebastián Nadal", "Managing Director / Co-founder", "RRHH / engagement", ls("Sebastián Nadal", "Mandü")),
    (14, "Mandü (Visma)", "PE", "Gianmarco Ynaba", "Country Manager Perú", "RRHH", ls("Gianmarco Ynaba", "Mandü")),
    (15, "Mandü (Visma)", "PE", "Alejandro Cortés", "Co-founder", "RRHH", ls("Alejandro Cortés", "Mandü")),
    (16, "Mandü (Visma)", "PE", "Emilio Fantozzi", "Co-founder", "RRHH", ls("Emilio Fantozzi", "Mandü")),
    (17, "Contagram (Visma)", "AR", "Jeremias Amaro", "Managing Director", "ERP / gestión pyme", li("jeremiasamaro")),
    (18, "Culqi", "PE", "Spencer Friedman", "CEO", "Pagos / cobro comercios", ls("Spencer Friedman", "Culqi")),
    (19, "Culqi", "PE", "Malena Funegra", "Ex-CEO / liderazgo", "Pagos comercios", ls("Malena Funegra", "Culqi")),
    (20, "Siesa", "CO", "Gabriel Montiel Rosas", "CEO", "ERP / gestión", ls("Gabriel Montiel Rosas", "Siesa")),
    (21, "Siesa", "CO", "Vicente Pava", "CEO / leadership", "ERP", ls("Vicente Pava", "Siesa")),
    (22, "Facturify", "MX", "László Palovits", "CEO / Co-founder", "Facturación electrónica", ls("Laszlo Palovits", "Facturify")),
    (23, "OBUMA", "CL", "Elisnordis Pérez Velázquez", "Fundador / CEO", "Facturación + gestión", li("elisnordis-p%C3%A9rez-vel%C3%A1zquez-ab852873")),
    (24, "KAME ERP", "CL", "Manuel Concha Muñoz", "CEO", "ERP pyme", ls("Manuel Concha", "KAME")),
    (25, "Bitec Software", "CL", "Max Carrizo Faune", "CEO", "Software gestión", ls("Max Carrizo", "Bitec")),
    (26, "Genomawork", "LatAm", "Daniel La Roche Contreras", "CEO / Co-founder", "Recruiting / ATS", ls("Daniel La Roche", "Genomawork")),
    (27, "Microsip", "MX", "Luis Arenal Mijares", "Dirección (2ª gen)", "ERP pyme", ls("Luis Arenal Mijares", "Microsip")),
    (28, "Microsip", "MX", "Daniel González González", "Dirección (2ª gen)", "ERP pyme", ls("Daniel González González", "Microsip")),
    (29, "Microsip", "MX", "Carlos González García", "Co-fundador", "ERP pyme", ls("Carlos González García", "Microsip")),
    (30, "CONTPAQi", "MX", "René Torres Fragoso", "Cofundador / Presidente", "Contable / nómina", ls("René Torres Fragoso", "CONTPAQi")),
    (31, "CONTPAQi", "MX", "Pedro Cambrón", "Head of Business Development", "Contable", ls("Pedro Cambrón", "CONTPAQi")),
    (32, "CONTPAQi", "MX", "Julián Cardona", "Ex Director Comercial", "Contable / canal", ls("Julián Cardona", "CONTPAQi")),
    (33, "Nubox", "CL", "Felipe Gómez", "CRO", "Contable / nómina", ls("Felipe Gómez", "Nubox CRO")),
    (34, "Aspel / Siigo", "MX", "Francisco Schnaas", "Ex Country Manager", "Contable / canal", ls("Francisco Schnaas", "Aspel")),
    (35, "Woffu", "ES", "Elisabeth Marín", "Managing Director", "Control horario / RRHH", ls("Elisabeth Marín", "Woffu")),
    (36, "TalentLMS", "ES/LatAm", "Helena Salsas Gratacós", "Chief Commercial Officer", "L&D / training", ls("Helena Salsas", "TalentLMS")),
    (37, "TalentLMS", "Global", "Dimitris Tsingos", "CEO", "L&D corporativo", ls("Dimitris Tsingos", "TalentLMS")),
    (38, "Pandapé", "MX", "Alejandro Valtierra", "KAM Senior", "ATS / HCM", ls("Alejandro Valtierra", "Pandapé")),
    (39, "Pandapé", "MX", "Jessica Sánchez Alarcón", "KAM Senior", "ATS / HCM", ls("Jessica Sánchez", "Pandapé")),
    (40, "Pandapé", "MX", "Héctor Orozco González", "Key Account Manager", "ATS", ls("Héctor Orozco", "Pandapé")),
    (41, "Aleluya", "CO", "Fabian Cuero Villegas", "Customer Success / Product", "Nómina", ls("Fabian Cuero", "Aleluya")),
    (42, "Microsip", "MX", "Luis Arenal Kuster", "Co-fundador", "ERP pyme", ls("Luis Arenal Kuster", "Microsip")),
    (43, "Microsip", "MX", "Germán Madero Ruiz", "Co-fundador", "ERP pyme", ls("Germán Madero Ruiz", "Microsip")),
    (44, "Factorial LatAm", "AR", "Martín Fernandez Fastuca", "Business LatAm AR", "RRHH / nómina", ls("Martín Fernandez Fastuca", "Factorial")),
    (45, "Siigo Aspel", "MX", "Juan Cesar", "Commercial Director", "Contable / admin", ls("Juan Cesar", "Siigo Aspel")),
    (46, "World Office", "CO", "Karen Johanna Rojas Daza", "Partner Consultor", "Contable / gestión", ls("Karen Johanna Rojas", "World Office")),
    (47, "Helisa", "CO", "Karina Diaz", "Asesora comercial", "Contable", ls("Karina Diaz", "Helisa")),
    (48, "Helisa", "CO", "John Rodriguez", "Asesor comercial", "Contable", ls("John Rodriguez", "Helisa")),
    (49, "Visma LatAm", "AR/LatAm", "Ana Paula Durán", "Liderazgo Mandü/Visma", "RRHH", ls("Ana Paula Durán", "Mandü Visma")),
    (50, "Visma LatAm", "PE", "Miluska Arias", "Liderazgo Mandü", "RRHH", ls("Miluska Arias", "Mandü")),
]


def main() -> None:
    # Replace weak #42 with a real named person
    styles = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=14, alignment=TA_CENTER, spaceAfter=4)
    sub = ParagraphStyle(
        "S", parent=styles["Normal"], fontSize=7.5, alignment=TA_CENTER,
        textColor=colors.HexColor("#444"), spaceAfter=8,
    )
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=6.2, leading=7.5, alignment=TA_LEFT)
    link_s = ParagraphStyle("L", parent=cell, textColor=colors.HexColor("#0A66C2"), fontSize=5.2, leading=6.5)

    doc = SimpleDocTemplate(
        str(OUT), pagesize=landscape(A4),
        leftMargin=7 * mm, rightMargin=7 * mm, topMargin=9 * mm, bottomMargin=9 * mm,
    )
    story = [
        Paragraph("Nexus — Joaquín · Tanda 2 (50) · Finanzas / RRHH LatAm", title),
        Paragraph(
            "SaaS finanzas / RRHH / empleo / ERP pyme. Distintos de Iván (100 + Tanda 2) y de Joaquín Tanda 1. "
            "Priorizá 1–26 (nombres fuertes).",
            sub,
        ),
        Spacer(1, 2),
    ]
    data = [["#", "Empresa", "Mercado", "Persona", "Cargo", "Vertical", "LinkedIn"]]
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
    table = Table(
        data,
        colWidths=[10 * mm, 32 * mm, 22 * mm, 38 * mm, 32 * mm, 32 * mm, 95 * mm],
        repeatRows=1,
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(table)
    doc.build(story)
    print(f"OK: {OUT}")


if __name__ == "__main__":
    main()
