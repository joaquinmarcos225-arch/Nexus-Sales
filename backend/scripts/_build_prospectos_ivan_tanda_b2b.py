# -*- coding: utf-8 -*-
"""Tanda B2B para Iván (mismo formato que la nueva tanda de Joaquín, sin repetir listas previas)."""
from __future__ import annotations

from pathlib import Path

import _build_prospectos_nueva_tanda_b2b as base

base.WHY.update({
    "Martech / adtech": "Vende a marcas y agencias; ciclo B2B consultivo",
    "Sustentabilidad": "Vende a empresas y retailers; necesita abrir cuentas",
})

OUT = Path.home() / "Downloads" / "Nexus_Ivan_Prospectos_Tanda_B2B.pdf"
OUT_CSV = Path.home() / "Downloads" / "Nexus_Ivan_Prospectos_Tanda_B2B.csv"

# (empresa, mercado, categoria, persona_conocida | "", rol_objetivo)
ROWS: list[tuple[str, str, str, str, str]] = [
    # Software factories
    ("Scio", "MX", "Software factory", "", "CEO / BizDev"),
    ("Ksquare", "MX", "Software factory", "", "VP Sales / BizDev"),
    ("Bitlogic", "AR", "Software factory", "", "CEO / BizDev"),
    ("Devlights", "AR", "Software factory", "", "CEO / BizDev"),
    ("Leniolabs", "AR", "Software factory", "", "CEO / BizDev"),
    ("Unagi", "AR", "Software factory", "", "CEO / BizDev"),
    ("Xoor", "AR", "Software factory", "", "CEO / BizDev"),
    ("Patagonian", "AR", "Software factory", "", "VP Sales / BizDev"),
    ("Lagash", "AR", "Software factory", "", "Director Comercial"),
    ("Snoop Consulting", "AR", "Software factory", "", "Director Comercial"),
    ("Nubiral", "AR/LatAm", "Software factory", "", "Director Comercial"),
    ("Arionkoder", "AR/UY", "Software factory", "", "CEO / BizDev"),
    ("Bixlabs", "UY", "Software factory", "", "CEO / BizDev"),
    ("Effectus Software", "UY", "Software factory", "", "CEO / BizDev"),
    ("Light-it", "UY", "Software factory", "", "CEO / BizDev"),
    ("Kaizen Softworks", "UY", "Software factory", "", "CEO / BizDev"),
    ("Xmartlabs", "UY", "Software factory", "", "CEO / BizDev"),
    ("Vairix", "UY", "Software factory", "", "CEO / BizDev"),
    ("Cleverit", "CL", "Software factory", "", "Gerente Comercial"),
    ("Sancrisoft", "CO", "Software factory", "", "CEO / BizDev"),
    # Fintech B2B
    ("Wibond", "AR", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Prometeo", "UY/LatAm", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Bankingly", "UY/LatAm", "Fintech B2B", "", "VP Sales"),
    ("dapp", "MX", "Fintech B2B", "", "CEO / Head of Sales"),
    ("ePayco", "CO", "Fintech B2B", "", "Gerente Comercial"),
    ("Mesfix", "CO", "Fintech B2B", "", "CEO / Gerente Comercial"),
    ("Klym", "CO/LatAm", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Kashio", "PE/LatAm", "Fintech B2B", "", "CEO / Head of Sales"),
    ("Prestamype", "PE", "Fintech B2B", "", "Gerente Comercial"),
    ("Facturedo", "PE", "Fintech B2B", "", "CEO / Gerente Comercial"),
    ("Rindegastos", "CL/LatAm", "Fintech B2B", "", "Head of Sales"),
    ("Tuu", "CL", "Fintech B2B", "", "Gerente Comercial"),
    # SaaS vertical
    ("Wispro", "AR/LatAm", "SaaS vertical", "", "CEO / Head of Sales"),
    ("Nubimetrics", "AR/LatAm", "SaaS vertical", "", "CEO / Head of Sales"),
    ("Real Trends", "AR/LatAm", "SaaS vertical", "", "CEO / Head of Sales"),
    ("Empretienda", "AR", "SaaS vertical", "", "CEO / Co-founder"),
    ("Fenicio", "UY/LatAm", "SaaS vertical", "", "CEO / Head of Sales"),
    ("Fracttal", "CL/LatAm", "SaaS vertical", "", "VP Sales / Head of Sales"),
    ("iConstruye", "CL", "SaaS vertical", "", "Gerente Comercial"),
    ("Planok", "CL/LatAm", "Proptech B2B", "", "Gerente Comercial"),
    ("Cuentas Claras", "CL", "Proptech B2B", "", "CEO / Gerente Comercial"),
    ("Kigo", "MX", "SaaS vertical", "", "Director Comercial"),
    # Logística B2B
    ("Ivoy", "MX", "Logística B2B", "", "Head of Sales"),
    ("Enviaclick", "MX/CO", "Logística B2B", "", "CEO / Head of Sales"),
    ("Mensajeros Urbanos", "CO", "Logística B2B", "", "Gerente Comercial"),
    ("Clicoh", "AR/MX", "Logística B2B", "", "Head of Sales"),
    ("Pickit", "AR/LatAm", "Logística B2B", "", "CEO / Head of Sales"),
    ("Rapiboy", "AR", "Logística B2B", "", "CEO / Gerente Comercial"),
    # Salud B2B
    ("Meddi", "MX", "Salud B2B", "", "CEO / Head of Sales"),
    ("SaludTools", "CO", "Salud B2B", "", "CEO / Gerente Comercial"),
    ("Doctocliq", "PE/LatAm", "Salud B2B", "", "CEO / Head of Sales"),
    ("Llamando al Doctor", "AR", "Salud B2B", "", "Head of B2B / Corporate"),
    ("Bewe", "ES/LatAm", "España → LatAm", "", "Head of Sales LatAm"),
    ("MediQuo", "ES/LatAm", "España → LatAm", "", "Head of B2B LatAm"),
    # RRHH
    ("Tu Recibo", "AR", "RRHH / beneficios", "", "CEO / Gerente Comercial"),
    ("Trabajando.com", "CL/LatAm", "RRHH / beneficios", "", "Gerente Comercial"),
    ("Acsendo", "CO/LatAm", "RRHH / beneficios", "", "CEO / Head of Sales"),
    ("Magneto365", "CO", "RRHH / beneficios", "", "Head of Sales"),
    ("Apli", "MX", "RRHH / beneficios", "", "CEO / Head of Sales"),
    ("Hunty", "CO", "RRHH / beneficios", "", "CEO / Head of B2B"),
    ("Torre", "CO/LatAm", "RRHH / beneficios", "", "Head of Sales"),
    # Edtech B2B
    ("Educabot", "AR/LatAm", "Edtech B2B", "", "CEO / Head of Sales"),
    ("Kuepa", "CO/LatAm", "Edtech B2B", "", "CEO / Head of B2B"),
    ("Odilo", "ES/LatAm", "España → LatAm", "", "Director LatAm"),
    ("Smowl", "ES/LatAm", "España → LatAm", "", "Head of Sales LatAm"),
    # Insurtech
    ("Weecover", "ES/LatAm", "Insurtech", "", "Country Manager LatAm"),
    ("Clupp", "MX", "Insurtech", "", "CEO / Head of B2B"),
    # Sustentabilidad
    ("Algramo", "CL/LatAm", "Sustentabilidad", "", "Head of Sales / Partnerships"),
    ("TriCiclos", "CL/LatAm", "Sustentabilidad", "", "Gerente Comercial"),
    # Security / IT
    ("BASE4 Security", "AR", "Security / IT", "", "Director Comercial"),
    ("Hacknoid", "CL/LatAm", "Security / IT", "", "CEO / Head of Sales"),
    ("Dreamlab", "CL/LatAm", "Security / IT", "", "Gerente Comercial"),
    ("Nivel4", "CL", "Security / IT", "", "Gerente Comercial"),
    ("Macroseguridad", "AR", "Security / IT", "", "Director Comercial"),
    # Martech / adtech
    ("Retargetly", "AR/LatAm", "Martech / adtech", "", "CEO / Head of Sales"),
    ("Jampp", "AR/LatAm", "Martech / adtech", "", "VP Sales LatAm"),
    ("Adsmovil", "CO/LatAm", "Martech / adtech", "", "Head of Sales"),
    ("Tiendeo", "ES/LatAm", "España → LatAm", "", "Country Manager LatAm"),
    # España → LatAm
    ("Nalanda", "ES/LatAm", "España → LatAm", "", "Director Comercial LatAm"),
    ("Cuatroochenta", "ES/LatAm", "España → LatAm", "", "Director Comercial LatAm"),
]


if __name__ == "__main__":
    base.main(
        source=ROWS, out=OUT, out_csv=OUT_CSV,
        heading="Tanda B2B para Iván", exclude=Path(__file__).name,
    )
