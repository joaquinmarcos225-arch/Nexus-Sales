# -*- coding: utf-8 -*-
"""Ivan Tanda 2: 50 SaaS finanzas/RRHH LatAm — nombres reales, sin repetir Ivan 100 ni Joaquin T1."""
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Ivan_Tanda2_50_Finanzas_RRHH.pdf"


def li(s: str) -> str:
    return f"https://www.linkedin.com/in/{s}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


ROWS = [
    (1, "ClickBalance", "MX", "Carles Cabre", "CEO / Board", "ERP + contabilidad pyme", li("ccabre")),
    (2, "Nominativa", "MX", "Carlos Daniel Muñoz", "CEO / Founder", "Nómina + workforce", li("carlosmumez")),
    (3, "Facturante", "AR", "Lorena Comino", "CEO / Co-founder", "Facturación electrónica", li("lorenacomino")),
    (4, "UWIGO", "CL", "Jorge Henríquez", "Fundador / Comercial", "SaaS contable estudios", li("jorgehenriqueza")),
    (5, "Senis Suite", "CL", "Cristian Valenzuela Serra", "Founder", "Automatización contable", li("cvalenzuelaserra")),
    (6, "eRev", "AR", "Marcelo Oscar Orazi", "CTO eRev / CEO Digital Do", "Facturación + gestión", li("marcelo-oscar-orazi-28690412")),
    (7, "Duemint", "CL/LatAm", "Pablo Eterovic", "CEO / Co-founder", "CxC / CxP / tesorería", li("peterovic")),
    (8, "Duemint", "CL", "Cristián Yoma", "Co-founder / Director", "Finanzas B2B", li("cyoma")),
    (9, "Rindegastos", "CL/LatAm", "Alfonso Cuadra", "Co-founder (ex CEO)", "Rendición de gastos", li("alfonso-cuadra")),
    (10, "Flujolink", "CL/PE", "Giovanni Medrano", "CEO", "Cobranza B2B", li("giodemedrano")),
    (11, "Gous", "CL/PE", "Leonardo Guerra Oliva", "CEO / Founder", "Nómina + asistencia", li("leonardo-guerra-oliva-b1547653")),
    (12, "Gous", "PE", "Daniela Ferreyros", "Head of Payroll Perú", "Nómina", ls("Daniela Ferreyros", "Gous")),
    (13, "SmartHR Latam", "PE", "Mauricio Paredes Camarena", "CEO / Founder", "RRHH + planilla", li("mparedescamarena")),
    (14, "Chapi", "CL", "Pablo de la Barra", "CEO / Co-founder", "Background check RRHH", li("pablo-de-la-barra-c")),
    (15, "Nomineros", "CO", "Fladir Aldana Arias", "Co-founder", "Software nómina", li("fladir-aldana-arias-7893708a")),
    (16, "Nomizen / Doing", "CO", "Luis Gabriel Varela", "Founder", "Nómina cloud", li("luis-gabriel-varela-berrio")),
    (17, "SAIREH", "CO", "Miguelangel Molina", "Founder", "Nómina + RRHH", li("miguelangel-molina")),
    (18, "Softland Chile", "CL", "David Nieto Herrera", "Gerente General", "ERP / gestión", li("david-nieto-herrera-b63b2020")),
    (19, "Helisa", "CO", "Alonso Aguilar", "Gerente General", "Contable + nómina", ls("Alonso Aguilar", "Helisa")),
    (20, "Helisa", "CO", "Yair Lopez", "Director de ventas", "Contable / comercial", li("yair-lopez-a08086320")),
    (21, "World Office", "CO", "Óscar Javier Sosa", "Gerente Desarrollo Cloud", "Contable / financiero", ls("Óscar Javier Sosa", "World Office")),
    (22, "Microsip", "MX", "Germán Madero Allegre", "Director General / Comercial", "ERP pyme", li("germ%C3%A1n-madero-allegre-9654222b")),
    (23, "CONTPAQi", "MX", "Marlene García", "Directora General", "Contable / nómina", li("marlene-garc%C3%ADa-a9bb943a")),
    (24, "CONTPAQi", "MX", "Arturo Mestas", "Chief Commercial Officer", "Contable / nómina", li("arturomestas")),
    (25, "Klyver", "MX", "Alejandro Martinez B.", "Founder / CEO", "ATS / recruiting", ls("Alejandro Martinez", "Klyver")),
    (26, "Pandapé", "LatAm", "Rodrigo Hipólito Correa", "Head of KAMs", "ATS / HCM", li("rodrigohipolitocorrea")),
    (27, "Grupo Sicoss", "MX", "Eduardo Sabatés Herrera", "Socio fundador", "Nómina / IMSS", li("esabates")),
    (28, "Siigo Aspel", "MX/LatAm", "David Ortiz", "CEO LatAm / Country MX", "Contable / admin", ls("David Ortiz", "Siigo Aspel")),
    (29, "Aspel", "MX", "María Erlly", "Gerente comercial", "Contable / admin", li("mar%C3%ADa-erlly-a71622290")),
    (30, "Factura.com", "MX", "Francisco González", "CEO / Co-founder", "Facturación electrónica", ls("Francisco González", "Factura.com")),
    (31, "CobranzaOnline", "CL", "Alejandro Perez Spencer", "Fundador y CEO", "Cobranza B2B", li("alejandro-perez-spencer")),
    (32, "CobranzaOnline", "CL", "Luis Briones", "CTO / Co-founder", "Cobranza SaaS", ls("Luis Briones", "CobranzaOnline")),
    (33, "Haulmer", "CL", "San Feng Diaz", "Founder / CEO", "Facturación + pagos pyme", li("san-feng-diaz-214495146")),
    (34, "Haulmer", "CL", "Enrique Alvarez", "CRO", "Facturación / fintech pyme", li("enrique-alvarez-47801025")),
    (35, "Nubox", "CL", "Pablo Teixeira", "Head of Sales", "Contable / nómina", li("teixeirapablom")),
    (36, "Nubox", "CL", "Carlo Franco", "Revenue Operations", "Contable / nómina", ls("Carlo Franco", "Nubox")),
    (37, "Loggro", "CO", "Carlos Alejandro Vasquez", "CEO / Founder", "ERP pyme", li("alejandrovasquezpsl")),
    (38, "Loggro", "CO", "Daniel Restrepo", "COO / CFO / Co-founder", "ERP pyme", ls("Daniel Restrepo", "Loggro")),
    (39, "Qenta", "CO", "Juan Suárez", "Founder / CEO", "Contable + facturación", li("juansuarezz")),
    (40, "Bizneo HR", "ES/LatAm", "Santiago Salas", "CEO / Founder", "Suite RRHH / ATS", li("santiagosalasromero")),
    (41, "Kenjo", "ES/LatAm", "David Padilla", "Co-founder / CEO", "HRIS pymes", ls("David Padilla", "Kenjo")),
    (42, "Woffu", "ES/LatAm", "Miguel Fresneda", "CEO / Co-founder", "Control horario / RRHH", li("miguelfresnedafresco")),
    (43, "Woffu", "ES", "Víctor D. Pérez", "Co-founder", "Control horario", li("v%C3%ADctor-d-p%C3%A9rez-rodr%C3%ADguez-38095b17")),
    (44, "CENTUM", "AR", "Juan Pablo Di Tommaso", "Co-founder / CEO", "ERP / gestión", li("juan-pablo-di-tommaso-erp")),
    (45, "Defontana", "CL", "Carlos Migliardi", "Head of Sales & Revenue", "ERP pyme", ls("Carlos Migliardi", "Defontana")),
    (46, "dey", "MX", "Oliver Babini", "Founder / CEO", "Nómina on-demand", ls("Oliver Babini", "dey")),
    (47, "HARO Salario", "MX", "Gabriel González Treviño", "CEO", "Salario on-demand / RRHH", li("gabriel-gonz%C3%A1lez-trevi%C3%B1o-49430b6a")),
    (48, "Global Software", "AR", "Fernando Hermo", "CEO", "Software de gestión", li("fernando-hermo-4597a823")),
    (49, "Helisa", "CO", "Andrés Aleman Cardenas", "Gerente regional", "Contable / comercial", li("andres-aleman-cardenas-83b630285")),
    (50, "Visma LatAm", "LatAm", "Álvaro Capobianco", "Presidente Visma LatAm", "RRHH + finanzas (grupo)", ls("Álvaro Capobianco", "Visma")),
]


def main() -> None:
    # Fix row 50 to a real named person — replace placeholder before build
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
        Paragraph("Nexus — Iván · Tanda 2 (50) · Finanzas / RRHH LatAm", title),
        Paragraph(
            "SaaS finanzas, contabilidad, facturación, cobranza, gastos, nómina o RRHH. "
            "Sin IA-first ni software a medida. Sin repeticiones vs PDF Iván (100) ni Joaquín Tanda 1. "
            "Priorizá 1–24 (nombres fuertes con LI).",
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
