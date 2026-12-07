# -*- coding: utf-8 -*-
"""Build PDF: 100 LatAm SaaS prospects (CEO / top sales) for Nexus."""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path.home() / "Downloads" / "Nexus_Tanda1-2_100_SaaS_LatAm.pdf"


def li(slug: str) -> str:
    return f"https://www.linkedin.com/in/{slug}"


def li_search(name: str, company: str) -> str:
    from urllib.parse import quote

    q = quote(f"{name} {company}")
    return f"https://www.linkedin.com/search/results/people/?keywords={q}"


# (tanda, #, empresa, mercado, persona, cargo, linkedin_url)
ROWS: list[tuple[int, int, str, str, str, str, str]] = [
    # —— TANDA 1 ——
    (1, 1, "AgendaPro", "CL", "Julio Andrés Guzmán", "CEO", li("julioagg")),
    (1, 2, "AgendaPro", "CL", "Matías Ulloa", "CRO", li_search("Matías Ulloa", "AgendaPro")),
    (1, 3, "AgendaPro", "CL", "Jesús Ramírez", "Head of Sales LatAm", li_search("Jesús Ramírez", "AgendaPro")),
    (1, 4, "Toku", "CL/MX/BR", "Cristina Etcheberry", "CEO", li("cristina-etcheberry-toku")),
    (1, 5, "Toku", "MX", "Francisca Noguera", "VP Ventas MX / Co-founder", li_search("Francisca Noguera", "Toku")),
    (1, 6, "Rankmi", "CL", "Enrique Besa", "CEO", li_search("Enrique Besa", "Rankmi")),
    (1, 7, "Nominapp", "CO/MX", "Andrés Ángel Cuervo", "CEO", li("andresangelc")),
    (1, 8, "Crehana", "PE/LatAm", "Diego Olcese", "CEO", li("diegoolcese")),
    (1, 9, "Ubits", "CO/MX", "Julián Melo", "CEO", li("julian-melo-ubits")),
    (1, 10, "Talana", "CL/PE", "Ignacio Spiniak", "CEO", li("ignacio-spiniak-71802121")),
    (1, 11, "Rex+", "CL/PE", "Andrés Gómez", "CEO", li("andr%C3%A9s-ignacio-g%C3%B3mez-l%C3%B3pez-139a1236")),
    (1, 12, "Nubox", "CL", "Carolina Samsing", "CEO", li_search("Carolina Samsing", "Nubox")),
    (1, 13, "GeoVictoria", "CL/LatAm", "Rodrigo Lewit", "Founder / CEO", li_search("Rodrigo Lewit", "GeoVictoria")),
    (1, 14, "GeoVictoria", "CL", "Francisca Astudillo", "CEO", li("francisca-astudillo-bessi-200b2432")),
    (1, 15, "Defontana", "CL", "Diego González", "CEO", li("diego-gonzalez-9b74b222")),
    (1, 16, "Laudus", "CL", "Juan Pablo Quintana", "CEO", li("juan-pablo-quintana")),
    (1, 17, "Wherex", "CL/LatAm", "Juan Carlos Hurtado", "CEO", li_search("Juan Carlos Hurtado", "Wherex")),
    (1, 18, "Wherex", "CL", "Felipe Manterola", "Co-founder / Sales", li_search("Felipe Manterola", "Wherex")),
    (1, 19, "Worky", "MX", "Maya Dadoo", "CEO", li_search("Maya Dadoo", "Worky")),
    (1, 20, "Runa HR", "MX", "Courtney McColgan", "CEO", li("courtney-mccolgan-7976873")),
    (1, 21, "Runa HR", "MX", "Ana Isabel Sordo", "CRO", li_search("Ana Isabel Sordo", "Runa")),
    (1, 22, "TADÁ", "MX", "Mauricio Vazquez", "CEO", li("mauricio-vazquez")),
    (1, 23, "TADÁ", "MX", "Gonzalo Gaitán", "Director Comercial", li_search("Gonzalo Gaitán", "TADÁ")),
    (1, 24, "Fortia", "MX", "Ponciano Betancourt", "Director General", li("ponciano-betancourt")),
    (1, 25, "Fortia", "MX", "Sergio Garza Govela", "Principal CEO", li("sergio-garza-govela-20a57126b")),
    (1, 26, "Zentric", "MX", "Carlos De León", "Director General", li_search("Carlos De León", "Zentric")),
    (1, 27, "Contabilium", "AR", "Leandro Halfon", "CEO", li("leandro-halfon")),
    (1, 28, "Lenox HR", "AR", "Augusto Makar", "Director Comercial", li("augustomakar")),
    (1, 29, "Hiring Room", "AR", "Tomás Bence Pieres", "CBO", li("tom%C3%A1s-bence-pieres-40256515")),
    (1, 30, "Finnegans", "AR", "Blas Briceño", "CEO", li("blasbriceno")),
    (1, 31, "Xubio", "AR/LatAm", "Guillermo Filia", "CEO", li("gfilia")),
    (1, 32, "Get on Board", "CL/LatAm", "Sergio Nouvel", "CEO", li("sergionouvel")),
    (1, 33, "Talently", "LatAm", "Domenica Obando", "CEO", li("domenicaobando")),
    (1, 34, "Truora", "CO/LatAm", "Daniel Bilbao", "CEO", li("danielbilbao")),
    (1, 35, "Pomelo", "AR/LatAm", "Gastón Irigoyen", "CEO", li("gastonirigoyen")),
    (1, 36, "Pomelo", "AR/LatAm", "Juan Fantoni", "CCO", li("juanfantoni")),
    (1, 37, "Riqra", "PE/LatAm", "Jaime Chiarella", "CEO", li("jaimechiarella")),
    (1, 38, "Transtecnia", "CL", "Jorge Valenzuela", "Founder", li_search("Jorge Valenzuela", "Transtecnia")),
    (1, 39, "Transtecnia", "CL", "Ivette Moraga", "Gerente General", li("ivette-moraga-086340144")),
    (1, 40, "VicoHR", "CL/LatAm", "Manuel Cas", "CEO", li("manuel-cas-0343ba9b")),
    (1, 41, "Easyvendor", "EC/LatAm", "Diego Maldonado", "CEO", li("diego-maldonado-2a026a109")),
    (1, 42, "Softland LatAm", "LatAm", "Alejandro Garcia", "Commercial Director LatAm", li("alejandro-garcia-7711031a")),
    (1, 43, "Softland Argentina", "AR", "Fabián Guerra", "Director Comercial", li("fabian-guerra-4ba4b49")),
    (1, 44, "Quotiza", "CL", "Erik From", "Co-founder", li_search("Erik From", "Quotiza")),
    (1, 45, "Quotiza", "CL", "Francisco Gonzalez", "Co-founder", li_search("Francisco Gonzalez", "Quotiza")),
    (1, 46, "Simetrik", "CO/LatAm", "Alejandro Casas", "CEO", li("alejandrocasas")),
    (1, 47, "Clara", "MX/BR/CO", "Gerry Giacomán", "CEO", li("gerrygiacoman")),
    (1, 48, "Conekta", "MX", "Héctor Cárdenas", "CEO", li("cardenashector")),
    (1, 49, "Bejerman", "AR", "Rodrigo Luis Hermida", "Presidente", li_search("Rodrigo Luis Hermida", "Bejerman")),
    (1, 50, "Get on Board", "CL/LatAm", "Agustina Colunga", "COO / Co-founder", li_search("Agustina Colunga", "Get on Board")),
    # —— TANDA 2 ——
    (2, 51, "Kushki", "EC/LatAm", "Aron Schwarzkopf", "CEO", li("aronschwarzkopf")),
    (2, 52, "Kushki", "CL/LatAm", "Jaime Domingo", "CRO", li("jaime-domingo-16084a")),
    (2, 53, "Kushki", "EC/MX", "Sebastián Castro", "Co-founder / President", li_search("Sebastián Castro", "Kushki")),
    (2, 54, "Belvo", "MX/BR", "Uri Tintore", "Co-CEO", li("uritintore")),
    (2, 55, "Fintoc", "CL/MX", "Cristóbal Griffero", "CEO", li("griffero")),
    (2, 56, "Koywe", "CL/LatAm", "Ignacio Detmer", "Co-founder", li("ignaciodetmer")),
    (2, 57, "Koywe", "CL/LatAm", "Guillermo Acuña", "Co-founder", li_search("Guillermo Acuña", "Koywe")),
    (2, 58, "Moova", "AR/LatAm", "Antonio Migliore", "CEO", li("antonio-tony-migliore")),
    (2, 59, "Syncfy / Paybook", "MX", "Gerardo Treviño", "Founder & CEO Syncfy", li("gerardotrevino")),
    (2, 60, "Cumplo", "CL/MX/PE", "Gonzalo Kirberg", "CEO", li("gonzalo-kirberg-267577")),
    (2, 61, "Bsale", "CL/PE/MX", "Gustavo Montero", "CEO", li("gustavo-montero-44287386")),
    (2, 62, "Rebill", "AR/LatAm", "Nahuel Candia", "CEO", li("nahuelcandia")),
    (2, 63, "Rebill", "LatAm", "Francisco Andrés León", "CSO / Co-founder", li("francisco-andres-leon")),
    (2, 64, "Cobru", "CO", "Juan Guillermo Sánchez", "CEO / Founder", li("juanguillermosanchez")),
    (2, 65, "Conta Simples", "BR", "Rodrigo Tognini", "CEO", li("rodrigo-tognini")),
    (2, 66, "Sesame HR", "ES/MX/LatAm", "Albert Soriano", "CEO", li("albertsoriano")),
    (2, 67, "Sesame HR", "MX", "Fernanda Cater Villarreal", "Country Manager MX", li_search("Fernanda Cater", "Sesame")),
    (2, 68, "Facturante", "AR", "Daniel Pili", "Co-founder & COO", li_search("Daniel Pili", "Facturante")),
    (2, 69, "Multivende", "CL/LatAm", "Matías Barahona", "CEO", li("mibaraho")),
    (2, 70, "Multivende", "LatAm", "Delphine Larvoire", "CRO", li("delphine-larvoire")),
    (2, 71, "Envíame", "CL/LatAm", "Nicolás Justiniano", "CRO / CFO / Co-founder", li("nicol%C3%A1s-justiniano-jaque-40440733")),
    (2, 72, "Envíame", "CL/PE", "David Berdichevsky", "Director Comercial", li_search("David Berdichevsky", "Envíame")),
    (2, 73, "Envíame", "LatAm", "Diego Díaz Valenzuela", "Director de Ventas LATAM", li("diego-d%C3%ADaz-valenzuela-45a7aa195")),
    (2, 74, "Grupo Tesys (Tango)", "AR", "Mario De Luca", "CEO (partner Tango)", li("mariojdeluca")),
    (2, 75, "Holded", "ES/LatAm", "Bernat Ripoll", "Co-CEO", li("ripollbernat")),
    (2, 76, "Holded", "ES/LatAm", "Javi Fondevila", "Co-CEO", li("javifondevila")),
    (2, 77, "Rebill", "AR", "Ariel Díaz Ailán", "Co-founder & COO", li_search("Ariel Díaz Ailán", "Rebill")),
    (2, 78, "Belvo", "MX/BR", "Pablo Viguera", "Co-CEO", li("viguerapablo")),
    (2, 79, "Justo (getjusto)", "CL/LatAm", "Rodrigo Segal", "CEO", li("rodrigosegal")),
    (2, 80, "Justo (getjusto)", "CL/LatAm", "Nicolás López Jullian", "Founder & CPO", li("nicolaslopezj")),
    (2, 81, "Wherex", "CL", "Francisco Puente", "Co-founder / Ops / CS", li_search("Francisco Puente", "Wherex")),
    (2, 82, "Wherex", "CL", "Christian Figueroa", "CTO / Co-leadership", li_search("Christian Figueroa", "Wherex")),
    (2, 83, "Rankmi", "CL", "Felipe Cuadra", "Co-founder / CHRO", li_search("Felipe Cuadra", "Rankmi")),
    (2, 84, "Alegra (borderline size)", "CO", "Santiago Villegas", "CTO / Co-founder (~540 emp: low priority)", li_search("Santiago Villegas", "Alegra")),
    (2, 85, "Toku", "CL", "Enzo Tamburini", "VP Ingeniería / Co-founder", li_search("Enzo Tamburini", "Toku")),
    (2, 86, "Pomelo", "AR", "Hernán Corral", "Co-founder", li_search("Hernán Corral", "Pomelo")),
    (2, 87, "Truora", "CO", "Maite Muñiz", "CPO / Co-founder", li_search("Maite Muñiz", "Truora")),
    (2, 88, "Truora", "CO", "María Juliana Hernández", "Head of Sales LATAM", li_search("María Juliana Hernández", "Truora")),
    (2, 89, "AgendaPro", "CL", "Agustín Birello", "Head of Sales Enablement", li_search("Agustín Birello", "AgendaPro")),
    (2, 90, "Crehana", "PE", "Rodolfo Dañino", "Co-founder", li_search("Rodolfo Dañino", "Crehana")),
    (2, 91, "Nominapp", "CO", "Head of Sales Nominapp", "Head of Sales", li_search("Nominapp", "Head of Sales")),
    (2, 92, "Quotiza", "CL", "Juan Pablo del Río", "Co-founder", li_search("Juan Pablo del Río", "Quotiza")),
    (2, 93, "Lenox HR", "AR", "Iván T.", "Director / Co-founder", li("ivanten79")),
    (2, 94, "Facturante", "AR", "Nicolas Martinez", "Head of Growth", li_search("Nicolas Martinez", "Facturante")),
    (2, 95, "Cumplo", "CL", "Nicolás Shea", "Founder / Chairman", li_search("Nicolás Shea", "Cumplo")),
    (2, 96, "Fintoc", "CL", "Head of Sales Fintoc", "Head of Sales", li_search("Fintoc", "Head of Sales")),
    (2, 97, "Moova", "AR", "Marcos Detry", "Co-founder / leadership", li_search("Marcos Detry", "Moova")),
    (2, 98, "Clara", "MX", "Head of Sales Clara MX", "Head of Sales MX", li_search("Clara", "Head of Sales Mexico")),
    (2, 99, "Conekta", "MX", "Cristina Randal", "Co-founder / leadership", li_search("Cristina Randal", "Conekta")),
    (2, 100, "Worky", "MX", "Oscar Castillo Barrón", "Co-founder", li_search("Oscar Castillo", "Worky")),
]


def main() -> None:
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "TitleES",
        parent=styles["Heading1"],
        fontSize=16,
        alignment=TA_CENTER,
        spaceAfter=6,
    )
    sub = ParagraphStyle(
        "SubES",
        parent=styles["Normal"],
        fontSize=8,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#444444"),
        spaceAfter=10,
    )
    cell = ParagraphStyle(
        "CellES",
        parent=styles["Normal"],
        fontSize=6.5,
        leading=8,
        alignment=TA_LEFT,
    )
    link_style = ParagraphStyle(
        "LinkES",
        parent=cell,
        textColor=colors.HexColor("#0A66C2"),
        fontSize=5.5,
        leading=7,
    )

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=landscape(A4),
        leftMargin=8 * mm,
        rightMargin=8 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
    )

    story = [
        Paragraph("Nexus Sales — 100 prospectos SaaS LatAm (Tanda 1 + 2)", title),
        Paragraph(
            "CEO o cargo comercial más alto · B2B SaaS · objetivo &lt;500 empleados · "
            "no outbound-AI tipo Nexus · LATAM. Headcount/cargos no auditados al 100%. "
            "Verificá LinkedIn antes de escribir. Excluí Alegra/Buk/Siigo corporativo por tamaño; "
            "filas 78–80 marcadas por posible &gt;500.",
            sub,
        ),
        Spacer(1, 4),
    ]

    header = ["T", "#", "Empresa", "Mercado", "Persona", "Cargo", "LinkedIn"]
    data = [header]
    for tanda, num, emp, mkt, person, role, url in ROWS:
        data.append(
            [
                str(tanda),
                str(num),
                Paragraph(emp, cell),
                Paragraph(mkt, cell),
                Paragraph(person, cell),
                Paragraph(role, cell),
                Paragraph(f'<link href="{url}">{url}</link>', link_style),
            ]
        )

    col_w = [12 * mm, 12 * mm, 38 * mm, 28 * mm, 42 * mm, 40 * mm, 105 * mm]
    table = Table(data, colWidths=col_w, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7),
                ("FONTSIZE", (0, 1), (-1, -1), 6.5),
                ("ALIGN", (0, 0), (1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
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
