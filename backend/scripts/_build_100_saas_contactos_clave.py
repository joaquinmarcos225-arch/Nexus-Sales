# -*- coding: utf-8 -*-
"""Contacto clave por empresa (lista 100 SaaS LatAm).

Prioridad: CRO / Head of Sales / Dir. Comercial → sino CEO / Co-founder.
Sin Brasil. Verificá cargo en LinkedIn antes de escribir.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_100_SaaS_LatAm_Contactos_Clave.pdf"
OUT_CSV = Path.home() / "Downloads" / "Nexus_100_SaaS_LatAm_Contactos_Clave.csv"


def li(slug: str) -> str:
    return f"https://www.linkedin.com/in/{slug}"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


# (#, empresa, mkt, persona, cargo, por_que, linkedin)
ROWS: list[tuple[int, str, str, str, str, str, str]] = [
    # Finanzas / pagos
    (1, "Toku", "CL/MX", "Cristina Etcheberry", "CEO", "Decisión / revenue", li("cristina-etcheberry-toku")),
    (2, "Kushki", "EC/LatAm", "Jaime Domingo", "CRO", "Revenue / ventas", li("jaime-domingo-16084a")),
    (3, "Fintoc", "CL/MX", "Cristóbal Griffero", "CEO", "Founder-led sales", li("griffero")),
    (4, "Belvo", "MX/LatAm", "Uri Tintore", "Co-CEO", "Go-to-market", li("uritintore")),
    (5, "Conekta", "MX", "Héctor Cárdenas", "CEO", "Decisión comercial", li("cardenashector")),
    (6, "Rebill", "AR/LatAm", "Nahuel Candia", "CEO", "Founder / sales", li("nahuelcandia")),
    (7, "Pomelo", "AR/LatAm", "Juan Fantoni", "CCO", "Comercial / partnerships", li("juanfantoni")),
    (8, "Cumplo", "CL/MX/PE", "Gonzalo Kirberg", "CEO", "Decisión / expansión", li("gonzalo-kirberg-267577")),
    (9, "Xepelin", "CL/MX", "Sebastián Kreis", "CEO / Co-founder", "Decisión / GTM", li("sebastiankreis")),
    (10, "Clara", "MX/CO", "Gerry Giacomán", "CEO", "Decisión / revenue", li("gerrygiacoman")),
    (11, "Koywe", "CL/LatAm", "Ignacio Detmer", "Co-founder", "GTM / partnerships", li("ignaciodetmer")),
    (12, "Clip", "MX", "Adolfo Babatz", "CEO", "Decisión (SMB sales reporta)", ls("Adolfo Babatz", "Clip")),
    (13, "Cobru", "CO", "Juan Guillermo Sánchez", "CEO / Founder", "Founder-led sales", li("juanguillermosanchez")),
    (14, "Syncfy (Paybook)", "MX", "Gerardo Treviño", "Founder & CEO Syncfy", "Decisión / GTM", li("gerardotrevino")),
    (15, "Yuno", "LatAm", "Santiago Ortí", "CEO / Co-founder", "Decisión / ventas", ls("Santiago Ortí", "Yuno")),
    (16, "Unnax", "ES/LatAm", "Iban Martínez", "CEO", "Decisión / LatAm sales", ls("Iban Martínez", "Unnax")),
    (17, "Cobee", "ES/MX", "Nacho Martínez", "CEO / Co-founder", "Decisión / expansión LatAm", ls("Nacho Martínez", "Cobee")),
    (18, "Payflow", "ES/MX", "Jordi Pons", "CEO / Co-founder", "Decisión / GTM", ls("Jordi Pons", "Payflow")),
    (19, "Osigu", "LatAm", "Fernando Botrán", "Founder / CEO", "Decisión / ventas", ls("Fernando Botrán", "Osigu")),
    (20, "Simetrik", "CO/LatAm", "Alejandro Casas", "CEO", "Decisión / revenue", li("alejandrocasas")),
    # Contable / ERP
    (21, "Contabilium", "AR", "Leandro Halfon", "CEO", "Decisión / ventas", li("leandro-halfon")),
    (22, "Xubio", "AR/LatAm", "Guillermo Filia", "CEO", "Decisión / GTM", li("gfilia")),
    (23, "Colppy", "AR", "Juan Ignacio Onetto", "CEO / Co-founder", "Decisión / ventas", li("jonetto")),
    (24, "Finnegans", "AR", "Blas Briceño", "CEO", "Decisión comercial", li("blasbriceno")),
    (25, "Nubox", "CL", "Rossella Sayago", "Director of Revenue", "Revenue / ventas", li("rossella-sayago-841a30a5")),
    (26, "Defontana", "CL", "Diego González", "CEO", "Decisión / canal", li("diego-gonzalez-9b74b222")),
    (27, "Laudus", "CL", "Juan Pablo Quintana", "CEO", "Founder-led sales", li("juan-pablo-quintana")),
    (28, "Bsale", "CL/PE/MX", "Gustavo Montero", "CEO", "Decisión / expansión", li("gustavo-montero-44287386")),
    (29, "Bind ERP", "MX", "Fernando Muñoz Roldan", "Head of Sales", "Ventas directas", li("ferignamuro")),
    (30, "ContaDIGITAL", "MX", "Edgar Navarro Gutiérrez", "CEO", "Decisión / ventas", li("edgar-navarro-guti%C3%A9rrez-524b6629")),
    (31, "Facturama", "MX", "Omar Romero", "CEO / Founder", "Founder-led sales", ls("Omar Romero", "Facturama")),
    (32, "Factúralo", "MX", "Director Comercial Factúralo", "Director Comercial", "Ventas (verificar nombre)", ls("FacturaLO", "Director Comercial")),
    (33, "Loggro", "CO", "Andrés Felipe Gaviria", "CEO / Co-founder", "Decisión / ventas", ls("Andrés Felipe Gaviria", "Loggro")),
    (34, "Qenta", "CO", "CEO / Comercial Qenta", "CEO / Head of Sales", "Decisión (verificar)", ls("Qenta", "CEO Colombia")),
    (35, "World Office", "CO", "Gerente Comercial World Office", "Gerente Comercial", "Ventas (verificar nombre)", ls("World Office", "Gerente Comercial")),
    (36, "Helisa", "CO", "Gerente Comercial Helisa", "Gerente Comercial", "Ventas (verificar nombre)", ls("Helisa", "Gerente Comercial")),
    (37, "Treinta", "CO", "Sergio Castro", "CEO / Co-founder", "Decisión / GTM", ls("Sergio Castro", "Treinta")),
    (38, "Rapifac", "PE", "CEO Rapifac", "CEO", "Decisión (verificar)", ls("Rapifac", "CEO")),
    (39, "Tributo Simple", "AR", "Agustín Segundo Sosa", "CEO / Co-founder", "Founder-led sales", ls("Agustin Sosa", "Tributo Simple")),
    (40, "Holded", "ES/LatAm", "Bernat Ripoll", "Co-CEO", "Decisión / GTM LatAm", li("ripollbernat")),
    (41, "Quipu", "ES", "Carlos Vera", "CEO / Co-founder", "Decisión / ventas", ls("Carlos Vera", "Quipu")),
    (42, "Billin", "ES", "David Franco", "CEO / Co-founder", "Decisión / ventas", ls("David Franco", "Billin")),
    (43, "Contasimple", "ES", "CEO Contasimple", "CEO", "Decisión (verificar)", ls("Contasimple", "CEO")),
    (44, "Stockagile", "ES", "CEO Stockagile", "CEO / Head of Sales", "Decisión (verificar)", ls("Stockagile", "CEO")),
    (45, "Declarando", "ES", "Marta Zaragozá", "CEO / Co-founder", "Decisión / GTM", ls("Marta Zaragozá", "Declarando")),
    (46, "Maxxa", "CL", "Cristian Eduardo Zapata", "Jefe Equipo Comercial", "Ventas pyme", ls("Cristian Zapata", "Maxxa")),
    (47, "Dux Software", "AR", "CEO / Comercial Dux", "CEO / Head of Sales", "Decisión (verificar)", ls("Dux Software", "CEO")),
    (48, "Facturante", "AR", "Daniel Pili", "Co-founder & COO", "Ops + GTM cercano a ventas", ls("Daniel Pili", "Facturante")),
    (49, "CENTUM", "AR", "Director Comercial CENTUM", "Director Comercial", "Ventas (verificar nombre)", ls("CENTUM", "Director Comercial")),
    (50, "Contagram", "AR", "CEO Contagram", "CEO", "Decisión (verificar)", ls("Contagram", "CEO")),
    # RRHH
    (51, "Rankmi", "CL/LatAm", "Enrique Besa", "CEO / Co-founder", "Decisión / GTM", li("enriquebesa")),
    (52, "Worky", "MX", "Maya Dadoo", "CEO", "Decisión / ventas", ls("Maya Dadoo", "Worky")),
    (53, "Runa", "MX", "Courtney McColgan", "CEO", "Decisión / revenue", li("courtney-mccolgan-7976873")),
    (54, "Talana", "CL/PE", "Ignacio Spiniak", "CEO", "Decisión / ventas", li("ignacio-spiniak-71802121")),
    (55, "Nominapp", "CO", "Andrés Ángel Cuervo", "CEO", "Decisión / GTM", li("andresangelc")),
    (56, "GeoVictoria", "CL/LatAm", "Francisca Astudillo", "CEO", "Decisión / expansión", li("francisca-astudillo-bessi-200b2432")),
    (57, "Rex+", "CL/PE", "Andrés Gómez", "CEO", "Decisión / ventas", li("andr%C3%A9s-ignacio-g%C3%B3mez-l%C3%B3pez-139a1236")),
    (58, "VicoHR", "CL/LatAm", "Manuel Cas", "CEO", "Decisión / GTM", li("manuel-cas-0343ba9b")),
    (59, "Lenox HR", "AR", "Augusto Makar", "Director Comercial", "Ventas", li("augustomakar")),
    (60, "e-Sueldos", "AR", "Néstor Adrián Palma", "CEO / Director", "Decisión / ventas", li("nestor-adrian-palma")),
    (61, "Hiring Room", "AR", "Tomás Bence Pieres", "CBO", "Business / ventas", li("tom%C3%A1s-bence-pieres-40256515")),
    (62, "Get on Board", "CL/LatAm", "Sergio Nouvel", "CEO", "Decisión / GTM", li("sergionouvel")),
    (63, "Pandapé", "MX/LatAm", "CEO / Comercial Pandapé", "CEO / Head of Sales", "Decisión (verificar)", ls("Pandapé", "CEO")),
    (64, "Orquest", "ES/LatAm", "Alberto Del Barrio", "CEO / Co-founder", "Decisión / LatAm", li("albertodelbarrio")),
    (65, "Factorial", "ES/LatAm", "Jordi Romero", "CEO / Co-founder", "Decisión / expansión LatAm", ls("Jordi Romero", "Factorial")),
    (66, "Sesame HR", "ES/MX/LatAm", "Albert Soriano", "CEO", "Decisión / LatAm sales", li("albertsoriano")),
    (67, "Kenjo", "ES/LatAm", "Daniel Tocino", "CEO / Co-founder", "Decisión / ventas", ls("Daniel Tocino", "Kenjo")),
    (68, "Bizneo", "ES/LatAm", "Director Comercial Bizneo", "Director Comercial", "Ventas (verificar nombre)", ls("Bizneo", "Director Comercial")),
    (69, "Endalia", "ES", "Director Comercial Endalia", "Director Comercial", "Ventas (verificar nombre)", ls("Endalia", "Director Comercial")),
    (70, "TADÁ", "MX", "Mauricio Vazquez", "CEO", "Decisión / ventas", li("mauricio-vazquez")),
    (71, "Fortia", "MX", "Ponciano Betancourt", "Director General", "Decisión comercial", li("ponciano-betancourt")),
    (72, "Humand", "AR/LatAm", "Nicolas Benenzon", "CEO", "Decisión / GTM", li("benenzon")),
    # Logística
    (73, "SimpliRoute", "CL/LatAm", "Martina Jaramillo", "CRO", "Revenue / ventas", li("jaramillomartina")),
    (74, "Drivin", "CL/LatAm", "Ernesto Goycoolea", "CEO / Co-founder", "Decisión / GTM", li("egoycool")),
    (75, "QuadMinds", "AR/LatAm", "Guillermo Castelli", "CEO / Founder", "Decisión / ventas", li("guillermo-castelli")),
    (76, "Beetrack", "CL/LatAm", "Sebastián Ojeda Yany", "Founder", "GTM / partnerships", li("sebastian-ojeda-yany-33065714")),
    (77, "Moova", "AR/LatAm", "Antonio Migliore", "CEO", "Decisión / expansión", li("antonio-tony-migliore")),
    (78, "Envíame", "CL/LatAm", "Nicolás Justiniano", "CRO / Co-founder", "Revenue / ventas", li("nicol%C3%A1s-justiniano-jaque-40440733")),
    (79, "SkydropX", "MX/LatAm", "Tavo Zambrano", "CEO / Co-founder", "Decisión / GTM", li("josezambrano")),
    (80, "Chazki", "PE/LatAm", "Gonzalo Begazo", "CEO / Co-founder", "Decisión / ventas", li("gonzalobegazo")),
    (81, "Nowports", "MX/LatAm", "Alfonso de los Ríos", "Founder / President", "Decisión / GTM", ls("Alfonso de los Ríos", "Nowports")),
    (82, "Wherex", "CL/LatAm", "Juan Carlos Hurtado", "CEO", "Decisión / ventas", ls("Juan Carlos Hurtado", "Wherex")),
    (83, "Riqra", "PE/LatAm", "Jaime Chiarella", "CEO", "Decisión / GTM", li("jaimechiarella")),
    (84, "Easyvendor", "EC/LatAm", "Diego Maldonado", "CEO", "Decisión / ventas", li("diego-maldonado-2a026a109")),
    # Ecommerce / retail / vertical
    (85, "Jumpseller", "CL/LatAm", "Tiago Matos", "Co-founder", "GTM / partnerships", li("tiagomatos")),
    (86, "Multivende", "CL/LatAm", "Delphine Larvoire", "CRO", "Revenue / ventas", li("delphine-larvoire")),
    (87, "AgendaPro", "CL/LatAm", "Julio Andrés Guzmán", "CEO", "Decisión / ventas", li("julioagg")),
    (88, "Fudo", "AR/LatAm", "Jorge Tabeni", "CRO", "Revenue / ventas", li("jorgetabeni")),
    (89, "Justo", "CL/LatAm", "Rodrigo Segal", "CEO", "Decisión / GTM", li("rodrigosegal")),
    (90, "Toteat", "CL/LatAm", "Hugo Ovando", "CEO", "Decisión / ventas", ls("Hugo Ovando", "Toteat")),
    (91, "Pulpos", "MX", "CEO Pulpos", "CEO", "Decisión (verificar)", ls("Pulpos", "CEO México POS")),
    (92, "ComunidadFeliz", "CL/LatAm", "Benjamín Díaz", "CEO / Co-founder", "Decisión / expansión", ls("Benjamín Díaz", "ComunidadFeliz")),
    # Identidad / security / edtech / otras
    (93, "Truora", "CO/LatAm", "Daniel Bilbao", "CEO", "Decisión / GTM", li("danielbilbao")),
    (94, "VU", "AR/LatAm", "Sebastián Straniero", "CEO / Co-founder", "Decisión / ventas", ls("Sebastián Straniero", "VU")),
    (95, "Hackmetrix", "CL/LatAm", "CEO Hackmetrix", "CEO", "Decisión (verificar)", ls("Hackmetrix", "CEO")),
    (96, "Fluid Attacks", "CO/LatAm", "CEO / Comercial Fluid Attacks", "CEO / Head of Sales", "Decisión (verificar)", ls("Fluid Attacks", "CEO")),
    (97, "Crehana", "PE/LatAm", "Diego Olcese", "CEO", "Decisión / B2B sales", li("diegoolcese")),
    (98, "Ubits", "CO/MX", "Julián Melo", "CEO", "Decisión / ventas", li("julian-melo-ubits")),
    (99, "Kunzapp", "MX/CL", "Laura Del Castillo", "CEO / Co-founder", "Decisión / GTM", ls("Laura Del Castillo", "Kunzapp")),
    (100, "Menta", "AR/LatAm", "Michelle Benenzon", "Founder", "Decisión / GTM", ls("Michelle Benenzon", "Menta")),
    (101, "Emblue", "AR/LatAm", "CEO / Comercial Emblue", "CEO / Head of Sales", "Decisión (verificar)", ls("Emblue", "CEO")),
    (102, "Doppler", "AR/LatAm", "CEO Doppler", "CEO", "Decisión (verificar)", ls("Doppler Email", "CEO")),
    (103, "Botmaker", "AR/LatAm", "CEO Botmaker", "CEO", "Decisión (verificar)", ls("Botmaker", "CEO")),
    (104, "Landbot", "ES/LatAm", "Jiaqi Pan", "CEO / Co-founder", "Decisión / LatAm", ls("Jiaqi Pan", "Landbot")),
    (105, "Linkaform", "MX", "CEO Linkaform", "CEO", "Decisión (verificar)", ls("Linkaform", "CEO")),
]


def main() -> None:
    assert len(ROWS) == 105, len(ROWS)

    lines = ["#,empresa,mercado,persona,cargo,por_que,linkedin"]
    for num, emp, mkt, person, role, why, url in ROWS:
        lines.append(
            f'{num},"{emp}","{mkt}","{person}","{role}","{why}","{url}"'
        )
    OUT_CSV.write_text("\n".join(lines) + "\n", encoding="utf-8")

    styles = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=13, alignment=TA_CENTER, spaceAfter=3)
    sub = ParagraphStyle(
        "S", parent=styles["Normal"], fontSize=7, alignment=TA_CENTER,
        textColor=colors.HexColor("#374151"), spaceAfter=6, leading=9,
    )
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=6, leading=7.5, alignment=TA_LEFT)
    link_s = ParagraphStyle("L", parent=cell, textColor=colors.HexColor("#0A66C2"), fontSize=5.5, leading=7)

    doc = SimpleDocTemplate(
        str(OUT), pagesize=landscape(A4),
        leftMargin=6 * mm, rightMargin=6 * mm, topMargin=8 * mm, bottomMargin=8 * mm,
    )
    story = [
        Paragraph("Nexus Sales — Contacto clave por empresa (105 SaaS LatAm)", title),
        Paragraph(
            "1 contacto por empresa · prioridad CRO / Head of Sales / Dir. Comercial · si no, CEO. "
            "LatAm hispano + ES · sin Brasil · no competencia outbound. "
            "Verificá cargo y headcount en LinkedIn antes de escribir. "
            "Filas con “(verificar)” = nombre o búsqueda abierta: confirmá la persona correcta.",
            sub,
        ),
        Spacer(1, 1),
    ]

    data = [["#", "Empresa", "Mkt", "Persona", "Cargo", "Por qué", "LinkedIn"]]
    for num, emp, mkt, person, role, why, url in ROWS:
        data.append([
            str(num),
            Paragraph(emp, cell),
            Paragraph(mkt, cell),
            Paragraph(person, cell),
            Paragraph(role, cell),
            Paragraph(why, cell),
            Paragraph(f'<link href="{url}">Abrir</link>', link_s),
        ])

    col_w = [10 * mm, 32 * mm, 18 * mm, 40 * mm, 36 * mm, 32 * mm, 55 * mm]
    table = Table(data, colWidths=col_w, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F4F6")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(table)
    doc.build(story)
    print(f"OK PDF -> {OUT}")
    print(f"OK CSV -> {OUT_CSV}")


if __name__ == "__main__":
    main()
