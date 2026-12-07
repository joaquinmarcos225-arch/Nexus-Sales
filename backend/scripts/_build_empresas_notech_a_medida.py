# -*- coding: utf-8 -*-
"""Empresas NO-software (sin I+D propio tipico) con escala/capital
para comprar desarrollo a medida. LatAm hispano + ES. Sin Brasil."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path.home() / "Downloads" / "Nexus_Empresas_NoTech_Software_a_Medida.pdf"
OUT_CSV = Path.home() / "Downloads" / "Nexus_Empresas_NoTech_Software_a_Medida.csv"


def ls(name: str, co: str) -> str:
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(f'{name} {co}')}"


def li(slug: str) -> str:
    return f"https://www.linkedin.com/in/{slug}"


# (#, empresa, país, sector, por_qué_fit, contacto_tipo, linkedin_buscar)
# Fit: operan con gente/procesos, no venden software, tienen escala → compran IT a medida
ROWS = [
    # —— Retail / consumo ——
    (1, "Farmacity", "AR", "Retail farmacias", "Cadena grande, ops/logística/CRM a medida", "CTO / Dir. Sistemas / Dir. Operaciones", ls("Director Sistemas", "Farmacity")),
    (2, "Coto", "AR", "Supermercados", "Retail scale, sistemas internos legacy", "Dir. Sistemas / CIO", ls("CIO", "Coto")),
    (3, "La Anónima", "AR", "Supermercados", "Cadena regional, digitalización ops", "Dir. IT / Operaciones", ls("Director IT", "La Anónima")),
    (4, "Jumbo / Cencosud (país AR/CL)", "AR/CL", "Retail", "Ops retail complejas (unidad país)", "Dir. Sistemas país", ls("Director Sistemas", "Cencosud Argentina")),
    (5, "Easy / Sodimac país", "AR/CL", "Home improvement", "Retail + logística + B2B", "Dir. IT / Digital", ls("Director IT", "Sodimac Argentina")),
    (6, "Falabella Retail país", "CL/PE/CO", "Retail", "Gran ops, proyectos digitales", "Dir. Digital / Sistemas", ls("Director Digital", "Falabella Chile")),
    (7, "Ripley", "CL/PE", "Retail", "Omnicanal / apps internas", "Dir. Tecnología / Digital", ls("Director Tecnología", "Ripley")),
    (8, "Coppel", "MX", "Retail crédito", "Escala MX, sistemas crédito/ops", "Dir. Sistemas / TI", ls("Director Sistemas", "Coppel")),
    (9, "Elektra / Grupo Salinas (retail)", "MX", "Retail", "Red de tiendas + crédito", "Dir. TI", ls("Director TI", "Elektra")),
    (10, "Liverpool", "MX", "Retail", "Omnicanal / ops", "Dir. Tecnología", ls("Director Tecnología", "Liverpool")),
    # —— Construcción / real estate / facilities ——
    (11, "IRSA", "AR", "Real estate", "Portfolios + ops, no es software house", "Dir. Sistemas / Operaciones", ls("Director Sistemas", "IRSA")),
    (12, "TGLT / desarrolladoras mid", "AR", "Desarrollos inmobiliarios", "Obra + ventas + postventa digital", "Gerente General / Dir. Ops", ls("Gerente General", "TGLT")),
    (13, "Besalco", "CL", "Construcción", "Obra / proyectos, IT de soporte", "Gerente TI / Sistemas", ls("Gerente TI", "Besalco")),
    (14, "Salfacorp", "CL", "Construcción / ingeniería", "Proyectos complejos, ERP/custom", "Gerente Sistemas", ls("Gerente Sistemas", "Salfacorp")),
    (15, "Grupo Avalanz / constructora mid MX", "MX", "Construcción", "Obra + comercial", "Dir. Sistemas", ls("Director Sistemas", "constructora México")),
    (16, "Paz Corp", "CL", "Inmobiliaria", "Ventas + postventa + admin", "Gerente Comercial / Sistemas", ls("Gerente Sistemas", "Paz Corp")),
    (17, "Inmobiliaria Aconcagua", "CL", "Inmobiliaria", "Desarrollos + CRM/ops", "Gerente Comercial", ls("Gerente Comercial", "Inmobiliaria Aconcagua")),
    (18, "Ruba", "MX", "Vivienda", "Desarrolladora, escala MX", "Dir. Sistemas / Comercial", ls("Director Sistemas", "Ruba")),
    # —— Logística / transporte / 3PL (operadores, no SaaS) ——
    (19, "Andreani", "AR", "Logística / courier", "Ops densas, WMS/TMS custom", "Dir. Tecnología / Ops", ls("Director Tecnología", "Andreani")),
    (20, "OCA", "AR", "Correo / paquetería", "Red nacional, sistemas ops", "Dir. Sistemas", ls("Director Sistemas", "OCA")),
    (21, "Cruz del Sur / Expreso", "AR", "Transporte pasajeros", "Flota + boletería + ops", "Gerente Sistemas", ls("Gerente Sistemas", "Cruz del Sur")),
    (22, "Chilexpress", "CL", "Courier", "Red país, IT de soporte", "Gerente TI", ls("Gerente TI", "Chilexpress")),
    (23, "Starken", "CL", "Courier", "Paquetería, ops", "Gerente Sistemas", ls("Gerente Sistemas", "Starken")),
    (24, "Estafeta", "MX", "Courier", "Escala MX", "Dir. TI", ls("Director TI", "Estafeta")),
    (25, "Treggo / operadores mid", "AR", "Last mile ops", "Operador (no producto SaaS puro)", "CEO / Ops", ls("CEO", "Treggo")),
    # —— Salud / clínicas / labs ——
    (26, "Swiss Medical Group", "AR", "Salud", "Red prestadores, HIS/custom", "Dir. Sistemas / Digital", ls("Director Sistemas", "Swiss Medical")),
    (27, "Hospital Italiano (área IT)", "AR", "Salud", "Gran prestador, proyectos clínicos", "Dir. Informática", ls("Director Informática", "Hospital Italiano")),
    (28, "OSDE (ops / IT)", "AR", "Prepaga", "Escala + procesos, no vende software", "Dir. Sistemas", ls("Director Sistemas", "OSDE")),
    (29, "Galeno", "AR", "Prepaga / salud", "Ops + afiliados", "Dir. Sistemas", ls("Director Sistemas", "Galeno")),
    (30, "Clínica Alemana", "CL", "Salud", "Prestador top, IT clínico", "Gerente TI", ls("Gerente TI", "Clínica Alemana")),
    (31, "RedSalud", "CL", "Salud", "Red clínicas", "Gerente Sistemas", ls("Gerente Sistemas", "RedSalud")),
    (32, "Sanitas / Bupa LatAm país", "CL/ES", "Salud", "Ops aseguradora/prestador", "Dir. Digital país", ls("Director Digital", "Bupa Chile")),
    (33, "Hospital Ángeles (grupo)", "MX", "Salud", "Red hospitalaria", "Dir. Sistemas", ls("Director Sistemas", "Hospital Ángeles")),
    (34, "Grupo Médica Sur", "MX", "Salud", "Prestador, digitalización", "Dir. TI", ls("Director TI", "Médica Sur")),
    # —— Educación / universidades / grupos ——
    (35, "UADE", "AR", "Educación", "Universidad, sistemas académicos", "Dir. Sistemas / TI", ls("Director Sistemas", "UADE")),
    (36, "Universidad de Belgrano", "AR", "Educación", "Admin + alumnos + CRM", "Dir. Informática", ls("Director Informática", "Universidad de Belgrano")),
    (37, "ITBA (área admin/IT)", "AR", "Educación", "Ops institucionales", "Dir. Sistemas", ls("Director Sistemas", "ITBA")),
    (38, "Universidad Andrés Bello", "CL", "Educación", "Escala, sistemas académicos", "Dir. TI", ls("Director TI", "UNAB")),
    (39, "DUOC UC", "CL", "Educación técnica", "Red sedes, ops", "Dir. Sistemas", ls("Director Sistemas", "Duoc UC")),
    (40, "Tecmilenio / Tec mid units", "MX", "Educación", "Ops educativas", "Dir. Sistemas", ls("Director Sistemas", "Tecmilenio")),
    # —— Industria / manufactura / agro ——
    (41, "Arcor", "AR", "Alimentos / manufactura", "Planta + supply, MES/custom", "Dir. Sistemas / Supply", ls("Director Sistemas", "Arcor")),
    (42, "Molinos Río de la Plata", "AR", "Alimentos", "Manufactura + comercial", "Dir. TI", ls("Director TI", "Molinos")),
    (43, "Bagley", "AR", "Alimentos", "Industria, procesos", "Dir. Sistemas", ls("Director Sistemas", "Bagley")),
    (44, "CCU", "CL", "Bebidas", "Producción + distribución", "Gerente TI", ls("Gerente TI", "CCU")),
    (45, "Embotelladora Andina", "CL", "Bebidas", "Ops Coca-Cola sistema", "Gerente Sistemas", ls("Gerente Sistemas", "Andina")),
    (46, "Grupo Bimbo (unidad país)", "MX/AR", "Alimentos", "Red plantas/distribución país", "Dir. TI país", ls("Director TI", "Bimbo Argentina")),
    (47, "Lala", "MX", "Lácteos", "Manufactura + ruta", "Dir. Sistemas", ls("Director Sistemas", "Grupo Lala")),
    (48, "Adecoagro", "AR", "Agroindustria", "Campo + planta, ops systems", "Dir. Sistemas", ls("Director Sistemas", "Adecoagro")),
    (49, "Los Grobo", "AR", "Agro", "Agro ops + comercial", "Gerente Sistemas", ls("Gerente Sistemas", "Los Grobo")),
    (50, "Vicentin / agro mid (verificar status)", "AR", "Agro / crushing", "Ops industriales", "Gerente TI", ls("Gerente TI", "agroindustria Argentina")),
    # —— Servicios financieros tradicionales (no fintech SaaS) ——
    (51, "Banco Galicia (área proyectos)", "AR", "Banca", "Compran vendors; no venden software product", "Dir. Transformación / Proveedores IT", ls("Director Transformación Digital", "Banco Galicia")),
    (52, "Banco Macro", "AR", "Banca", "Proyectos IT con vendors", "Dir. Sistemas", ls("Director Sistemas", "Banco Macro")),
    (53, "Banco Estado (área digital)", "CL", "Banca", "Proyectos con integradores", "Gerente Proyectos Digitales", ls("Gerente Proyectos", "Banco Estado")),
    (54, "BCI", "CL", "Banca", "IT + vendors", "Gerente Transformación", ls("Gerente Transformación", "BCI")),
    (55, "Banorte (unidad digital)", "MX", "Banca", "Compras de desarrollo", "Dir. Desarrollo / Vendors", ls("Director Desarrollo", "Banorte")),
    (56, "Grupo Sancor Seguros", "AR", "Seguros", "Core + canales, vendors", "Dir. Sistemas", ls("Director Sistemas", "Sancor Seguros")),
    (57, "La Caja / Assurant país", "AR", "Seguros", "Ops seguros", "Dir. TI", ls("Director TI", "La Caja Seguros")),
    (58, "Consorcio Seguros", "CL", "Seguros", "Proyectos core/custom", "Gerente TI", ls("Gerente TI", "Consorcio Seguros")),
    # —— Energía / utilities / telco ops ——
    (59, "Edenor", "AR", "Energía / distribución", "Ops red + clientes", "Dir. Sistemas", ls("Director Sistemas", "Edenor")),
    (60, "Edesur", "AR", "Energía", "Ops + medidores + clientes", "Dir. TI", ls("Director TI", "Edesur")),
    (61, "Metrogas", "AR/CL", "Gas", "Distribución + atención", "Gerente Sistemas", ls("Gerente Sistemas", "Metrogas")),
    (62, "Enel Distribución país", "CL/CO", "Energía", "Ops distribución", "Gerente TI país", ls("Gerente TI", "Enel Chile")),
    (63, "AySA", "AR", "Agua", "Infra + clientes + field ops", "Dir. Sistemas", ls("Director Sistemas", "AySA")),
    # —— Hospitality / turismo / aerolíneas ——
    (64, "Aerolíneas Argentinas", "AR", "Aerolínea", "Ops + sistemas, vendors", "Dir. Sistemas", ls("Director Sistemas", "Aerolíneas Argentinas")),
    (65, "LATAM Airlines (país)", "CL/PE/CO", "Aerolínea", "Ops país / proyectos", "Gerente TI país", ls("Gerente TI", "LATAM Airlines Chile")),
    (66, "Despegar (ops; ojo: tiene tech)", "AR/LatAm", "Travel", "Mejor: hoteles/operaadores abajo", "—", ls("Director Sistemas", "hotel chain LatAm")),
    (67, "Grupo Hotelero Santa Fe", "MX", "Hotelería", "Cadena, PMS/custom", "Dir. Sistemas", ls("Director Sistemas", "Grupo Hotelero Santa Fe")),
    (68, "Atton Hotels / mid chains CL", "CL", "Hotelería", "Ops hotelera", "Gerente Sistemas", ls("Gerente Sistemas", "Atton Hotels")),
    (69, "Blue Diamond / cadenas Caribe (ES desk)", "ES/LatAm", "Hotelería", "Grupo hotelero", "Dir. IT", ls("Director IT", "Blue Diamond Resorts")),
    # —— Wholesale / distribución / B2B tradicional ——
    (70, "Distribuidora Sur / mayoristas mid AR", "AR", "Distribución", "Ruteo + pedidos + stock", "Gerente Comercial / Sistemas", ls("Gerente Sistemas", "distribuidora mayorista Argentina")),
    (71, "Grupo Queruclor / químicos mid", "AR", "Química / B2B", "Industria + comercial", "Gerente General", ls("Gerente General", "Queruclor")),
    (72, "Cetrogar", "AR", "Retail electro", "Cadena regional", "Dir. Sistemas", ls("Director Sistemas", "Cetrogar")),
    (73, "Frávega", "AR", "Retail electro", "Cadena, ops/crédito", "Dir. Sistemas", ls("Director Sistemas", "Frávega")),
    (74, "Garbarino (si activa) / similar", "AR", "Retail", "Retail ops", "Dir. TI", ls("Director TI", "Garbarino")),
    (75, "Office Depot México", "MX", "Retail B2B/B2C", "Cadena + B2B", "Dir. Sistemas", ls("Director Sistemas", "Office Depot México")),
    # —— Profesionales / servicios con escala ——
    (76, "Pistrelli / firmas mid (contable)", "AR", "Servicios profesionales", "Procesos + clientes, software interno", "Socio Ops / TI", ls("Socio", "estudio contable Argentina")),
    (77, "Estudio Beccar Varela (IT)", "AR", "Legal", "Estudio grande, tools internos", "Dir. IT / Knowledge", ls("Director IT", "Beccar Varela")),
    (78, "Marval O'Farrell (IT)", "AR", "Legal", "Estudio top, proyectos IT", "Dir. Tecnología", ls("Director Tecnología", "Marval")),
    (79, "Carey (IT)", "CL", "Legal", "Estudio, sistemas internos", "Gerente TI", ls("Gerente TI", "Carey")),
    (80, "Basham Ringe y Correa (IT)", "MX", "Legal", "Estudio, tools", "Dir. IT", ls("Director IT", "Basham")),
]


def main() -> None:
    # Drop weak row 66 placeholder note - replace with a real hotel group
    rows = []
    for r in ROWS:
        if r[0] == 66:
            rows.append((
                66, "Hoteles City Express", "MX", "Hotelería",
                "Cadena MX, PMS/ops (no software house)",
                "Dir. Sistemas / Ops",
                ls("Director Sistemas", "City Express Hotels"),
            ))
        else:
            rows.append(r)

    lines = ["#,empresa,pais,sector,por_que_fit,contacto_tipo,linkedin"]
    for num, emp, pais, sector, why, contact, url in rows:
        lines.append(f'{num},"{emp}","{pais}","{sector}","{why}","{contact}","{url}"')
    OUT_CSV.write_text("\n".join(lines) + "\n", encoding="utf-8")

    styles = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=13, alignment=TA_CENTER, spaceAfter=3)
    sub = ParagraphStyle(
        "S", parent=styles["Normal"], fontSize=7, alignment=TA_CENTER,
        textColor=colors.HexColor("#374151"), spaceAfter=6, leading=9,
    )
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=5.8, leading=7.2, alignment=TA_LEFT)
    link_s = ParagraphStyle("L", parent=cell, textColor=colors.HexColor("#0A66C2"), fontSize=5.2, leading=6.5)

    doc = SimpleDocTemplate(
        str(OUT), pagesize=landscape(A4),
        leftMargin=6 * mm, rightMargin=6 * mm, topMargin=8 * mm, bottomMargin=8 * mm,
    )
    story = [
        Paragraph("Empresas NO-tech · buen capital · candidatas a software a medida", title),
        Paragraph(
            "Criterio: <b>no desarrollan software como producto</b> (retail, salud, industria, banca, logística, etc.), "
            "tienen <b>escala/empleados</b> para pagar proyectos, y suelen comprar a vendors/integradores. "
            "LatAm hispano + ES · sin Brasil. Contacto típico: CIO / Dir. Sistemas / Dir. Operaciones / Transformación. "
            "Verificá en LinkedIn que no tengan fábrica de software interna grande.",
            sub,
        ),
        Spacer(1, 1),
    ]

    data = [["#", "Empresa", "País", "Sector", "Por qué encaja", "A quién escribir", "LinkedIn"]]
    for num, emp, pais, sector, why, contact, url in rows:
        data.append([
            str(num),
            Paragraph(emp, cell),
            Paragraph(pais, cell),
            Paragraph(sector, cell),
            Paragraph(why, cell),
            Paragraph(contact, cell),
            Paragraph(f'<link href="{url}">Buscar</link>', link_s),
        ])

    col_w = [10 * mm, 38 * mm, 16 * mm, 28 * mm, 52 * mm, 42 * mm, 40 * mm]
    table = Table(data, colWidths=col_w, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14532d")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 7),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0FDF4")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(table)
    doc.build(story)
    print(f"OK PDF -> {OUT}")
    print(f"OK CSV -> {OUT_CSV}")
    print(f"total={len(rows)}")


if __name__ == "__main__":
    main()
