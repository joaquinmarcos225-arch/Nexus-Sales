"""Anclas de contexto humanas para outreach (evitar «Te escribo por tu rol…» en loop)."""

from __future__ import annotations

import hashlib
from typing import Literal

Channel = Literal["email", "linkedin", "whatsapp", "call"]

# Subcadenas que indican enganche personal (contexto empresa/rol, sin meta-venta).
HUMAN_ANCHOR_MARKERS: tuple[str, ...] = (
    "te escribo por",
    "te contacto",
    "te busco",
    "te escribí",
    "quería escribirte",
    "quería pasarte",
    "quería comentarte",
    "quería conectar",
    "pensé en",
    "vi tu",
    "vi ",
    "me crucé",
    "llegué a vos",
    "me pareció",
    "estuve viendo",
    "estuve revisando",
    "por lo que hace",
    "por lo que vi",
    "por tu perfil",
    "por tu trabajo",
    "por tu lugar",
    "desde ",
    "respecto a",
    "en ",
    "como ",
)


def _stable_index(*, seed: str, n: int) -> int:
    if n <= 0:
        return 0
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % n


def has_outreach_human_anchor(text: str | None) -> bool:
    low = (text or "").strip().lower()
    if not low:
        return False
    if any(
        bad in low
        for bad in (
            "sin ir directo",
            "sin ir al pitch",
            "no te vengo a vender",
            "antes de proponerte",
        )
    ):
        return False
    return any(marker in low for marker in HUMAN_ANCHOR_MARKERS)


def pick_outreach_context_anchor(
    *,
    empresa: str | None,
    rol: str | None = None,
    seed: str = "",
    channel: Channel | str = "linkedin",
    avoid: tuple[str, ...] = (),
) -> str:
    """
    Una línea que contextualiza el contacto sin la plantilla repetida de rol.
    Estable por seed (prospecto/campaña) para no cambiar en cada refresh.
    `avoid`: frases que la plantilla ya usa («te contacto», «pensé en»…), para no repetirlas.
    """
    emp = (empresa or "").strip()
    role = (rol or "").strip()
    if role.lower() in ("tu rol", "—", "-"):
        role = ""

    ch = str(channel or "linkedin").strip().lower()
    seed_key = f"{seed}|{ch}|anchor|{emp}|{role}"

    if emp and role:
        opts = (
            f"Vi {emp} y me pareció oportuno escribirte por tu lugar como {role}.",
            f"Te contacto por lo que vi de {emp} y tu rol como {role}.",
            f"Quería comentarte algo corto, pensando en tu lugar como {role} en {emp}.",
            f"Te escribo por {emp}, por tu lugar como {role}.",
            f"Estuve revisando {emp} y llegué a vos por tu perfil como {role}.",
            f"Llegué a vos como {role} de {emp}.",
        )
    elif emp:
        opts = (
            f"Vi {emp} y pensé en escribirte.",
            f"Me puse en contacto por lo que hace {emp}.",
            f"Quería comentarte algo sobre lo que hacen en {emp}.",
            f"Te escribo pensando en el equipo de {emp}.",
            f"Estuve viendo {emp} y me pareció que valía la pena contactarte.",
            f"Llegué a vos por {emp}.",
        )
    elif role:
        opts = (
            f"Te contacto por tu perfil como {role}.",
            f"Te escribí pensando en tu lugar como {role}.",
            f"Vi tu perfil como {role} y quise escribirte.",
            f"Llegué a vos por tu perfil como {role}.",
        )
    else:
        opts = (
            "Quería pasarte un mensaje corto.",
            "Te escribo con una consulta breve.",
            "Quería conectar un momento.",
        )

    return _pick_avoiding(opts, seed_key=seed_key, avoid=avoid)


def _pick_avoiding(opts: tuple[str, ...], *, seed_key: str, avoid: tuple[str, ...]) -> str:
    bad = tuple(a.lower() for a in avoid if a)
    usable = tuple(o for o in opts if not any(b in o.lower() for b in bad)) or opts
    return usable[_stable_index(seed=seed_key, n=len(usable))]


def pick_outreach_reason(
    *,
    empresa: str | None,
    rol: str | None,
    reason: str,
    seed: str = "",
    avoid: tuple[str, ...] = (),
) -> str:
    """
    Enganche + motivo en una sola frase («Pensé en vos como CEO de Acme porque…»):
    nunca deja el «Pensé en…» colgado sin decir por qué.
    """
    emp = (empresa or "").strip()
    role = (rol or "").strip()
    if role.lower() in ("tu rol", "—", "-"):
        role = ""
    r = (reason or "").strip()
    if not r:
        return pick_outreach_context_anchor_short(empresa=emp or None, rol=role or None, seed=seed, avoid=avoid)
    seed_key = f"{seed}|reason|{emp}|{role}"
    if emp and role:
        opts = (
            f"Pensé en vos como {role} de {emp} porque {r}",
            f"Te escribo por tu lugar como {role} en {emp}, porque {r}",
            f"Como {role} de {emp}, creo que esto te puede servir: {r}",
            f"Me crucé con {emp} y pensé en vos como {role}, porque {r}",
            f"Vi lo que hacen en {emp} y, como {role}, creo que te puede interesar: {r}",
        )
    elif emp:
        opts = (
            f"Pensé en {emp} porque {r}",
            f"Vi lo que hacen en {emp} y creo que les puede servir: {r}",
            f"Te escribo por {emp}, porque {r}",
        )
    elif role:
        opts = (
            f"Pensé en vos como {role} porque {r}",
            f"Como {role}, creo que esto te puede servir: {r}",
        )
    else:
        opts = (f"Te escribo porque {r}",)
    return _pick_avoiding(opts, seed_key=seed_key, avoid=avoid)


def pick_outreach_context_anchor_short(
    *,
    empresa: str | None,
    rol: str | None = None,
    seed: str = "",
    channel: Channel | str = "linkedin",
    avoid: tuple[str, ...] = (),
) -> str:
    """Versión más corta (LinkedIn/WhatsApp)."""
    emp = (empresa or "").strip()
    role = (rol or "").strip()
    if role.lower() in ("tu rol", "—", "-"):
        role = ""
    seed_key = f"{seed}|{channel}|anchor-short|{emp}|{role}"

    if emp and role:
        opts = (
            f"Vi {emp} y tu perfil como {role}.",
            f"Te escribo por tu perfil como {role} en {emp}.",
            f"Vi tu lugar como {role} en {emp}.",
        )
    elif emp:
        opts = (
            f"Te escribo por {emp}.",
            f"Vi {emp} y quería conectar.",
        )
    elif role:
        opts = (
            f"Te escribo por tu perfil como {role}.",
            f"Vi tu perfil como {role}.",
        )
    else:
        opts = ("Te escribo un momento.",)

    return _pick_avoiding(opts, seed_key=seed_key, avoid=avoid)
