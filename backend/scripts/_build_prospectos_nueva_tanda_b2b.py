# -*- coding: utf-8 -*-
"""Nueva tanda de prospectos B2B para Nexus Sales (sin repetir listas anteriores).

LatAm hispano + ES · sin Brasil · <=500 empleados aprox. · no competencia
(sin herramientas de outbound / CRM de mensajería / soporte conversacional / agencias de lead gen).
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

SCRIPTS = Path(__file__).resolve().parent
OUT = Path.home() / "Downloads" / "Nexus_Prospectos_Nueva_Tanda_B2B.pdf"
OUT_CSV = Path.home() / "Downloads" / "Nexus_Prospectos_Nueva_Tanda_B2B.csv"

WHY = {
    "Fintech B2B": "Vende a empresas / pymes; ciclo consultivo con SDRs",
    "SaaS vertical": "Pyme como cliente; necesita volumen de reuniones",
    "Software factory": "Vive de conseguir clientes B2B nuevos (outbound clave)",
    "Logística B2B": "Vende a ecommerce / industria; equipo comercial chico",
    "Agtech": "Vende a productores y agro-empresas; prospección manual",
    "RRHH / beneficios": "Vende a RRHH de empresas medianas",
    "Legal / firma": "Vende a estudios y áreas legales; ticket recurrente",
    "Proptech B2B": "Vende a inmobiliarias; mercado atomizado",
    "Salud B2B": "Vende a clínicas / consultorios; muchos decisores",
    "Edtech B2B": "Vende capacitación corporativa a RRHH",
    "Insurtech": "Vende a empresas / brokers; canal B2B",
    "Energía / industria": "Vende a empresas con consumo alto; ticket grande",
    "Security / IT": "Vende a CTO/CISO; ciclo largo, necesita pipeline",
    "España → LatAm": "Expandiéndose en LatAm; necesita abrir mercado",
}

# (empresa, mercado, categoria, persona_conocida | "", rol_objetivo)
ROWS: list[tuple[str, str, str, str, str]] = [
    # Fintech B2B
    ("Jeeves", "MX/LatAm", "Fintech B2B", "Dileep Thazhmon", "CEO / Head of Sales"),
    ("Payana", "CO", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Cobre", "CO", "Fintech B2B", "", "Head of Sales / CRO"),
    ("Finkargo", "CO/MX", "Fintech B2B", "", "CEO / Director Comercial"),
    ("Ontop", "CO/LatAm", "Fintech B2B", "", "VP Sales / CRO"),
    ("Mendel", "MX", "Fintech B2B", "", "Head of Sales"),
    ("R2", "MX/LatAm", "Fintech B2B", "", "CEO / Head of Partnerships"),
    ("Covalto", "MX", "Fintech B2B", "", "Director Comercial"),
    ("Tapi", "AR/LatAm", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Increase", "AR", "Fintech B2B", "", "Head of Sales"),
    ("Geopagos", "AR/LatAm", "Fintech B2B", "", "CCO / Director Comercial"),
    ("Pagos360", "AR", "Fintech B2B", "", "CEO / Gerente Comercial"),
    ("Mobbex", "AR", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Floid", "CL/LatAm", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Khipu", "CL", "Fintech B2B", "", "Gerente Comercial"),
    ("Flow", "CL", "Fintech B2B", "", "Gerente Comercial"),
    ("Haulmer", "CL", "Fintech B2B", "", "Head of Sales"),
    ("Minu", "MX", "RRHH / beneficios", "", "CEO / Head of Sales"),
    # SaaS vertical
    ("Alegra", "CO/LatAm", "SaaS vertical", "", "VP Sales / Head of Sales"),
    ("Kame ERP", "CL", "SaaS vertical", "", "Gerente Comercial"),
    ("Obuma", "CL", "SaaS vertical", "", "CEO / Gerente Comercial"),
    ("Relbase", "CL", "SaaS vertical", "", "CEO / Head of Sales"),
    ("Maxirest", "AR", "SaaS vertical", "", "Gerente Comercial"),
    ("Tokko Broker", "AR/LatAm", "Proptech B2B", "", "CEO / Head of Sales"),
    ("Wasi", "CO/LatAm", "Proptech B2B", "", "CEO / Gerente Comercial"),
    ("EasyBroker", "MX/LatAm", "Proptech B2B", "", "CEO / Head of Sales"),
    ("Wivo", "CL", "Proptech B2B", "", "CEO / Head of Sales"),
    ("Ubiqo", "MX", "SaaS vertical", "", "Director Comercial"),
    ("Dentalink", "CL/LatAm", "Salud B2B", "", "Head of Sales"),
    ("Reservo", "CL/LatAm", "Salud B2B", "", "CEO / Gerente Comercial"),
    ("Encuadrado", "CL", "Salud B2B", "", "CEO / Co-founder"),
    ("Medilink", "CL", "Salud B2B", "", "Gerente Comercial"),
    ("Nimbo", "MX", "Salud B2B", "", "CEO / Director Comercial"),
    # Legal / firma
    ("Lemontech", "CL/LatAm", "Legal / firma", "", "VP Sales / Head of Sales"),
    ("Webdox", "CL/LatAm", "Legal / firma", "", "CEO / Head of Sales"),
    ("Legalario", "MX", "Legal / firma", "", "CEO / Director Comercial"),
    ("Mifiel", "MX", "Legal / firma", "", "CEO / Head of Sales"),
    ("Auco", "CO", "Legal / firma", "", "CEO / Head of Sales"),
    ("Encode", "AR", "Legal / firma", "", "Gerente Comercial"),
    ("Signaturit", "ES/LatAm", "España → LatAm", "", "Country Manager LatAm / Head of Sales"),
    ("Lleida.net", "ES/LatAm", "España → LatAm", "", "Director Comercial LatAm"),
    # Software factories
    ("Hexacta", "AR/UY", "Software factory", "", "Director Comercial / BizDev"),
    ("Qubika", "UY/AR", "Software factory", "", "VP Sales / BizDev"),
    ("Sophilabs", "UY", "Software factory", "", "CEO / BizDev"),
    ("Octobot", "UY", "Software factory", "", "CEO / BizDev"),
    ("Rootstrap", "UY/AR", "Software factory", "", "VP Sales / BizDev"),
    ("Nearsure", "UY/LatAm", "Software factory", "", "VP Sales / BizDev"),
    ("Coderio", "AR/LatAm", "Software factory", "", "CEO / Director Comercial"),
    ("Making Sense", "AR", "Software factory", "", "VP Sales / BizDev"),
    ("Santex", "AR", "Software factory", "", "Director Comercial"),
    ("10Pines", "AR", "Software factory", "", "Socio / BizDev"),
    ("Pernix", "CR", "Software factory", "", "CEO / BizDev"),
    ("Density Labs", "MX", "Software factory", "", "CEO / BizDev"),
    ("Tekton Labs", "PE", "Software factory", "", "CEO / Head of Sales"),
    ("Koombea", "CO", "Software factory", "", "VP Sales / BizDev"),
    ("Imagine Apps", "CO", "Software factory", "", "CEO / BizDev"),
    ("Arkano Software", "ES/LatAm", "Software factory", "", "Director Comercial"),
    ("Codika", "UY", "Software factory", "", "CEO / BizDev"),
    ("Truextend", "BO/LatAm", "Software factory", "", "CEO / BizDev"),
    ("Jalasoft", "BO", "Software factory", "", "Director Comercial"),
    # Logística B2B
    ("Nuvocargo", "MX", "Logística B2B", "Deepak Chhugani", "CEO / Head of Sales"),
    ("Liftit", "CO/LatAm", "Logística B2B", "", "Head of Sales"),
    ("Treggo", "AR", "Logística B2B", "", "CEO / Gerente Comercial"),
    ("Avancargo", "AR", "Logística B2B", "", "CEO / Head of Sales"),
    ("Boxful", "SV/GT", "Logística B2B", "", "CEO / Gerente Comercial"),
    ("Zubale", "MX/LatAm", "Logística B2B", "", "Head of Sales"),
    ("Frubana", "CO/MX", "Logística B2B", "Fabián Gómez", "CEO / Head of Sales"),
    ("Chiper", "CO/MX", "Logística B2B", "", "Head of Sales"),
    ("Tul", "CO", "Logística B2B", "", "Head of Sales"),
    ("Cargamos", "MX", "Logística B2B", "", "CEO / Head of Sales"),
    ("Shippify", "EC/LatAm", "Logística B2B", "", "CEO / Head of Sales"),
    ("Enviaya", "MX", "Logística B2B", "", "CEO / Gerente Comercial"),
    # Agtech
    ("Agrofy", "AR/LatAm", "Agtech", "", "Head of Sales B2B"),
    ("Auravant", "AR/LatAm", "Agtech", "", "CEO / Head of Sales"),
    ("Kilimo", "AR/LatAm", "Agtech", "", "CEO / Head of Sales"),
    ("ucrop.it", "AR", "Agtech", "", "CEO / BizDev"),
    ("DeepAgro", "AR", "Agtech", "", "CEO / Gerente Comercial"),
    ("Instacrops", "CL/LatAm", "Agtech", "", "CEO / Head of Sales"),
    ("Tambero.com", "AR/LatAm", "Agtech", "", "CEO"),
    ("Agree Market", "AR", "Agtech", "", "CEO / Gerente Comercial"),
    # RRHH / beneficios
    ("Emi Labs", "AR/LatAm", "RRHH / beneficios", "", "Head of Sales"),
    ("Evaluar.com", "AR/LatAm", "RRHH / beneficios", "", "CEO / Gerente Comercial"),
    ("Talently", "PE/LatAm", "RRHH / beneficios", "", "CEO / Head of Sales"),
    ("Bonda", "AR", "RRHH / beneficios", "", "CEO / Gerente Comercial"),
    ("Workana", "AR/LatAm", "RRHH / beneficios", "Tomás O'Farrell", "CEO / Head of Enterprise"),
    ("Betterfly", "CL/LatAm", "Insurtech", "Eduardo della Maggiora", "CEO / Head of Sales"),
    # Insurtech
    ("Crabi", "MX", "Insurtech", "", "Head of Sales B2B"),
    ("123Seguro", "AR", "Insurtech", "", "Head of B2B / Partnerships"),
    ("Klimber", "AR/LatAm", "Insurtech", "", "CEO / Head of Sales"),
    ("Bdeo", "ES/LatAm", "Insurtech", "", "Country Manager LatAm"),
    # Edtech B2B
    ("Platzi", "CO/MX/LatAm", "Edtech B2B", "John Freddy Vega", "CEO / Head of Platzi Business"),
    ("Coderhouse", "AR/LatAm", "Edtech B2B", "", "Head of B2B / Corporate"),
    ("Genially", "ES/LatAm", "España → LatAm", "", "Head of Sales LatAm"),
    ("Henry", "AR/LatAm", "Edtech B2B", "", "Head of B2B / Hiring partners"),
    # Energía / industria
    ("Bia Energy", "CO", "Energía / industria", "", "Head of Sales"),
    ("Enerbit", "CO", "Energía / industria", "", "Gerente Comercial"),
    ("Solcor", "CL/LatAm", "Energía / industria", "", "Gerente Comercial"),
    # Security / IT
    ("Onapsis", "AR/LatAm", "Security / IT", "", "Director Comercial LatAm"),
    ("Faraday Security", "AR", "Security / IT", "", "CEO / Head of Sales"),
    ("Nubity", "AR/MX", "Security / IT", "", "Director Comercial"),
    ("Seedtag", "ES/LatAm", "España → LatAm", "", "Country Manager LatAm"),
    ("Metricool", "ES/LatAm", "España → LatAm", "", "Head of Sales / Partnerships"),
]


def prior_names(exclude: str) -> str:
    text = []
    for p in SCRIPTS.glob("_build_*.py"):
        if p.name == exclude:
            continue
        text.append(p.read_text(encoding="utf-8", errors="ignore").lower())
    return "\n".join(text)


def search_url(company: str, role: str, person: str) -> str:
    if person:
        kw = f"{person} {company}"
    else:
        first_role = re.split(r"[/(]", role)[0].strip()
        kw = f"{company} {first_role}"
    return f"https://www.linkedin.com/search/results/people/?keywords={quote(kw)}"


def main(
    source=ROWS, out=OUT, out_csv=OUT_CSV, heading="Nueva tanda B2B", exclude=Path(__file__).name,
) -> None:
    prev = prior_names(exclude)
    rows = []
    dupes = []
    for raw, mkt, cat, person, role in source:
        emp = raw
        if re.search(rf"[\"'(]\s*{re.escape(emp.lower())}\s*[\"',]", prev):
            dupes.append(emp)
            continue
        rows.append((emp, mkt, cat, person, role, WHY[cat], search_url(emp, role, person)))
    if dupes:
        print("Descartadas por estar en listas previas:", ", ".join(dupes))

    lines = ["#,empresa,mercado,categoria,persona,rol_a_contactar,por_que_nexus,linkedin"]
    for i, (emp, mkt, cat, person, role, why, url) in enumerate(rows, 1):
        lines.append(f'{i},"{emp}","{mkt}","{cat}","{person}","{role}","{why}","{url}"')
    out_csv.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    styles = getSampleStyleSheet()
    title = ParagraphStyle("T", parent=styles["Heading1"], fontSize=13, alignment=TA_CENTER, spaceAfter=3)
    sub = ParagraphStyle(
        "S", parent=styles["Normal"], fontSize=7, alignment=TA_CENTER,
        textColor=colors.HexColor("#374151"), spaceAfter=6, leading=9,
    )
    cell = ParagraphStyle("C", parent=styles["Normal"], fontSize=6.3, leading=7.8, alignment=TA_LEFT)
    link_s = ParagraphStyle("L", parent=cell, textColor=colors.HexColor("#0A66C2"))

    doc = SimpleDocTemplate(
        str(out), pagesize=landscape(A4),
        leftMargin=6 * mm, rightMargin=6 * mm, topMargin=8 * mm, bottomMargin=8 * mm,
    )
    story = [
        Paragraph(f"Nexus Sales — {heading} ({len(rows)} empresas)", title),
        Paragraph(
            "Empresas nuevas (no repiten las listas SaaS / no-tech anteriores) · LatAm hispano + ES · sin Brasil · "
            "≤500 empleados aprox. · no competencia. "
            "“Buscar” abre la búsqueda de LinkedIn con empresa + rol: elegí a la persona con ese cargo. "
            "Verificá cargo y headcount antes de escribir.",
            sub,
        ),
        Spacer(1, 1),
    ]
    data = [["#", "Empresa", "Mkt", "Segmento", "Persona", "A quién escribir", "Por qué Nexus", "LinkedIn"]]
    for i, (emp, mkt, cat, person, role, why, url) in enumerate(rows, 1):
        data.append([
            str(i), Paragraph(emp, cell), Paragraph(mkt, cell), Paragraph(cat, cell),
            Paragraph(person or "—", cell), Paragraph(role, cell), Paragraph(why, cell),
            Paragraph(f'<link href="{url}">Buscar</link>', link_s),
        ])
    table = Table(
        data,
        colWidths=[9 * mm, 32 * mm, 20 * mm, 28 * mm, 32 * mm, 45 * mm, 90 * mm, 16 * mm],
        repeatRows=1,
    )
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
    print(f"OK {len(rows)} empresas")
    print(f"PDF -> {out}")
    print(f"CSV -> {out_csv}")


if __name__ == "__main__":
    main()
