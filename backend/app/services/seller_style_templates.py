"""Ejemplos de «Mi estilo» → estructura reutilizable con marcadores ([Nombre], [Empresa], [Rol])."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, Literal

ExampleKind = Literal["cold", "fu", "reply"]

STYLE_SHARE_PER_10 = 9

_NAME = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+"
_PROPER_WORD = r"[A-ZÁÉÍÓÚÑ0-9][\w&\-]*(?:\.[a-z]{2,4})?"
_PROPER = rf"{_PROPER_WORD}(?: {_PROPER_WORD}){{0,3}}"
_ROLE_WORD = r"(?:[A-ZÁÉÍÓÚÑ][\wáéíóúñ]*|de|del|y|e)"

_GREETING_NAME_RE = re.compile(
    rf"^(\s*(?i:hola|buen d[ií]a|buenos d[ií]as|buenas tardes|buenas noches|buenas|qu[eé] tal|estimad[oa])"
    rf"[ \t]*,?[ \t]*)"
    rf"({_NAME})\b"
)

_ROLE_HEAD = (
    r"(?:director|directora|gerente|jef[ea]|head|l[ií]der|responsable|encargad[oa]|coordinador(?:a)?|"
    r"manager|vp|vicepresident[ea]|presidente|presidenta|ceo|cto|coo|cfo|cmo|cro|cio|founder|co-?founder|"
    r"fundador(?:a)?|co-?fundador(?:a)?|soci[oa]|due[ñn][oa]|owner|analista|ejecutiv[oa]|"
    r"especialista|consultor(?:a)?|supervisor(?:a)?|administrador(?:a)?|account executive|sdr|bdr)"
)
_ROLE_PHRASE = rf"(?i:{_ROLE_HEAD}\b[^,.;:\n¿?!\[\]]{{0,50}}?)"
_AFTER_COMPANY = r"(?=\s*(?:[,.;:!?¿\n]|$)|[ \t]+(?i:y|para|porque|que|con)\b)"

_COMPANY_PATTERNS = (
    re.compile(
        rf"(?i:\b(?:como|sos|eres|siendo|est[aá]s como) )(?P<rol>{_ROLE_PHRASE})(?i: (?:en|de) )"
        rf"(?P<emp>{_PROPER}){_AFTER_COMPANY}"
    ),
    re.compile(rf"(?i:\b(?:como|sos|eres|siendo) )(?P<rol>{_ROLE_PHRASE})(?=\s*[,.;:!?\n]|$)"),
    re.compile(
        rf"(?i:\b(?:hacen|hac[eé]s|trabaj[aá]s|trabajan|est[aá]s|est[aá]n|labur[aá]s) en )"
        rf"(?P<emp>{_PROPER}){_AFTER_COMPANY}"
    ),
    re.compile(
        rf"(?i:\b(?:vi|mir[eé]|revis[eé]|conoc[ií]|vi lo de|estuve viendo|estaba viendo) )"
        rf"(?P<emp>{_PROPER}){_AFTER_COMPANY}"
    ),
    re.compile(
        rf"(?i:\b(?:tu|su) (?:rol|puesto|cargo|lugar|trabajo|posici[oó]n) (?:como|de) )"
        rf"(?P<rol>[^,.\n¿?!]{{3,60}}?)(?i: en )(?P<emp>{_PROPER})"
    ),
    re.compile(
        rf"(?i:\b(?:tu|su) (?:rol|puesto|cargo|lugar|trabajo|posici[oó]n|equipo|perfil|empresa) en )"
        rf"(?P<emp>{_PROPER})"
    ),
    re.compile(rf"(?i:\bcomo )(?P<rol>{_ROLE_WORD}(?: {_ROLE_WORD}){{0,5}})(?i: (?:en|de) )(?P<emp>{_PROPER})"),
    re.compile(rf"(?i:\b(?:equipo|gente) de )(?P<emp>{_PROPER})"),
    re.compile(rf"(?i:\b(?:a|para) (?:ustedes|vos|ti) en )(?P<emp>{_PROPER})"),
)

_PLACEHOLDER_RE = re.compile(r"\[[^\]\n]{1,30}\]")
_CAP_TOKEN_RE = re.compile(r"[A-ZÁÉÍÓÚÑ][\w&\-]*")
_SUBJECT_RE = re.compile(r"^\s*(?i:asunto|subject)\s*:\s*(.+)$")
_CLOSING_RE = re.compile(
    r"^\s*(?i:saludos|un saludo|abrazo|un abrazo|gracias|muchas gracias|slds|atte|atentamente|cordialmente|quedo atent[oa])\b"
)

_FOLLOW_UP_RE = re.compile(
    r"\b(retomo|retomando|te escrib[ií] (?:hace|la semana|el otro|d[ií]as)|te hab[ií]a escrito|"
    r"vuelvo a escribirte|vuelvo a contactarte|sigo por ac[aá]|como te coment[eé]|por si se perdi[oó]|"
    r"no s[eé] si (?:llegaste|viste|pudiste)|te dejo de molestar|[uú]ltimo mensaje|"
    r"mi mensaje anterior|mensaje de la semana pasada|siguiendo (?:mi|el) mensaje)\b",
    re.I,
)
_REPLY_RE = re.compile(
    r"\b(gracias por (?:tu|la|su) respuesta|gracias por responder|gracias por contestar|"
    r"me alegra que|qu[eé] bueno que te interese|perfecto,? te paso)\b",
    re.I,
)

_ALWAYS_OK = {
    "linkedin", "whatsapp", "gmail", "google", "meet", "zoom", "teams", "email", "mail", "ia", "ai",
    "crm", "b2b", "b2c", "saas", "latam", "lunes", "martes", "miercoles", "jueves", "viernes",
    "sabado", "domingo", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "setiembre", "octubre", "noviembre", "diciembre", "argentina", "chile", "mexico",
    "colombia", "peru", "uruguay", "paraguay", "bolivia", "ecuador", "espana", "latinoamerica",
}


@dataclass(frozen=True)
class SellerTemplate:
    subject: str | None
    body: str


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower().strip()


def example_kind(text: str | None) -> ExampleKind:
    raw = text or ""
    if _REPLY_RE.search(raw):
        return "reply"
    if _FOLLOW_UP_RE.search(raw):
        return "fu"
    return "cold"


def _known_words(terms: Iterable[str]) -> set[str]:
    out = set(_ALWAYS_OK)
    for term in terms:
        for word in re.findall(r"[\w&\-]+", term or ""):
            out.add(_fold(word))
    return out


def _replace_literal(text: str, literal: str, marker: str) -> str:
    if not literal.strip():
        return text
    return re.sub(rf"(?<![\w\[]){re.escape(literal)}(?![\w\]])", marker, text)


def _at_sentence_start(text: str, pos: int) -> bool:
    before = text[:pos].rstrip(" \t")
    return not before or before[-1] in ".!?¿¡:;\n,(\"'"


def _signature_lines(lines: list[str], sender: str) -> set[int]:
    skip: set[int] = set()
    sender_f = _fold(sender)
    for i, line in enumerate(lines):
        if _CLOSING_RE.match(line):
            skip.update(range(i, len(lines)))
            break
        if sender_f and len(line.split()) <= 6 and _fold(line).startswith(sender_f):
            skip.add(i)
    return skip


def _has_unknown_proper_names(text: str, known: set[str], sender: str) -> bool:
    lines = text.split("\n")
    signature = _signature_lines(lines, sender)
    for i, line in enumerate(lines):
        if i in signature:
            continue
        scrubbed = _PLACEHOLDER_RE.sub(lambda m: " " * len(m.group(0)), line)
        for m in _CAP_TOKEN_RE.finditer(scrubbed):
            token = m.group(0)
            if _at_sentence_start(scrubbed, m.start()):
                continue
            if len(token) == 1 and token not in "AEOUY":
                return True
            if token.isupper() and len(token) <= 3:
                continue
            if _fold(token) in known:
                continue
            return True
    return False


def prepare_seller_template(
    example: str | None,
    *,
    sender: str = "",
    brand: str = "",
    product: str = "",
) -> SellerTemplate | None:
    """
    Convierte un ejemplo real del SDR en estructura con marcadores.
    None si el ejemplo nombra algo que no se puede adaptar (otra empresa, otro producto):
    usarlo tal cual le mandaría al prospecto datos de otro.
    """
    text = (example or "").replace("\r\n", "\n").strip()
    if not text:
        return None

    subject: str | None = None
    lines = text.split("\n")
    m_subj = _SUBJECT_RE.match(lines[0])
    if m_subj:
        subject = m_subj.group(1).strip()
        text = "\n".join(lines[1:]).strip()
        if not text:
            return None

    known = _known_words((sender, brand, product))
    known_full = {_fold(x) for x in (sender, brand, product) if x}

    m_greet = _GREETING_NAME_RE.match(text)
    if m_greet and _fold(m_greet.group(2)) not in known:
        name = m_greet.group(2)
        text = _replace_literal(text, name, "[Nombre]")
        if subject:
            subject = _replace_literal(subject, name, "[Nombre]")

    for pattern in _COMPANY_PATTERNS:
        for m in list(pattern.finditer(text)):
            emp = (m.groupdict().get("emp") or "").strip()
            rol = (m.groupdict().get("rol") or "").strip()
            if emp and (_fold(emp) in known_full or _fold(emp) in known):
                continue
            if not emp and not rol:
                continue
            if rol:
                text = _replace_literal(text, rol, "[Rol]")
                if subject:
                    subject = _replace_literal(subject, rol, "[Rol]")
            if emp:
                text = _replace_literal(text, emp, "[Empresa]")
                if subject:
                    subject = _replace_literal(subject, emp, "[Empresa]")

    if _has_unknown_proper_names(text, known, sender):
        return None
    if subject and _has_unknown_proper_names(subject, known, sender):
        subject = None
    return SellerTemplate(subject=subject, body=text)


MARKERS = {"nombre": "[Nombre]", "empresa": "[Empresa]", "rol": "[Rol]"}
_CONNECTOR = r"(?:como|de|del|en|para|a|al|con|sobre|desde)"
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])[ \t]+")
_CLAUSE_SPLIT_RE = re.compile(r"(,[ \t]+|[ \t]+y[ \t]+|:[ \t]+)")
_DANGLING_RE = re.compile(
    r"\b(?:tu|su) (?:rol|puesto|cargo|lugar|trabajo|posici[oó]n|equipo|perfil|empresa)(?: actual)?"
    r"[ \t]*[.!?]*[ \t]*$",
    re.I,
)


def _upper_first(text: str) -> str:
    for i, ch in enumerate(text):
        if ch.isalpha():
            return text[:i] + ch.upper() + text[i + 1:]
        if ch not in " \t¿¡\"'(":
            return text
    return text


def _tidy(text: str) -> str:
    out = re.sub(r"[ \t]{2,}", " ", text)
    out = re.sub(r"[ \t]+([,.;:!?])", r"\1", out)
    out = re.sub(r",[ \t]*([.!?])", r"\1", out)
    out = re.sub(r",{2,}", ",", out)
    return out


def _drop_marker_clauses(sentence: str, markers: list[str]) -> str | None:
    m_end = re.search(r"[.!?]+[\"')]*[ \t]*$", sentence)
    punct = m_end.group(0).strip() if m_end else ""
    core = sentence[: m_end.start()] if m_end else sentence
    pieces = _CLAUSE_SPLIT_RE.split(core)
    clauses = pieces[0::2]
    if len(clauses) < 2:
        return None
    keep = [not any(mk in c for mk in markers) for c in clauses]
    if not any(keep) or all(keep):
        return None
    out = ""
    for i, clause in enumerate(clauses):
        if not keep[i]:
            continue
        if out:
            out += pieces[2 * i - 1]
        out += clause
    out = out.strip()
    if not keep[0]:
        out = _upper_first(out)
    return out + punct


def _omit_in_sentence(sentence: str, gone: list[str], present: list[str]) -> str:
    here = [mk for mk in gone if mk in sentence]
    if not here:
        return sentence
    if not any(mk in sentence for mk in present):
        reduced = _drop_marker_clauses(sentence, here)
        if reduced is not None:
            return reduced
    out = sentence
    if MARKERS["rol"] in here and MARKERS["empresa"] in present:
        out = re.sub(
            rf"\b(sos|eres|es)[ \t]+{re.escape(MARKERS['rol'])}[ \t]+(?:en|de|del)[ \t]+(?={re.escape(MARKERS['empresa'])})",
            lambda m: "está en " if m.group(1).lower() == "es" else "estás en ",
            out,
            flags=re.I,
        )
    for mk in here:
        out = re.sub(rf"[ \t]+{_CONNECTOR}[ \t]+{re.escape(mk)}", "", out, flags=re.I)
    if any(mk in out for mk in here) or _DANGLING_RE.search(out):
        return ""
    return out


def omit_missing_markers(text: str | None, missing: Iterable[str]) -> str:
    """
    Quita del mensaje los marcadores sin dato: «Hola [Nombre],» → «Hola,»;
    «Vi [Empresa] y pensé en vos.» → «Pensé en vos.»; frase que solo existe por el dato → afuera.
    """
    out = text or ""
    gone = [MARKERS[k] for k in missing if k in MARKERS]
    if not gone or not any(mk in out for mk in gone):
        return out
    present = [mk for mk in MARKERS.values() if mk not in gone]
    name = MARKERS["nombre"]
    lines: list[str] = []
    for line in out.split("\n"):
        if not any(mk in line for mk in gone):
            lines.append(line)
            continue
        new = line
        if name in gone and name in new:
            stripped = re.sub(rf"[ \t]*{re.escape(name)}", "", new)
            lead = re.match(r"^[ \t]*[,;:][ \t]*", stripped)
            new = _upper_first(stripped[lead.end():]) if lead else stripped
        others = [mk for mk in gone if mk != name]
        if any(mk in new for mk in others):
            parts = [_omit_in_sentence(s, others, present) for s in _SENTENCE_SPLIT_RE.split(new)]
            new = " ".join(p for p in parts if p.strip())
        new = _tidy(new).rstrip()
        if new.strip():
            lines.append(new)
    joined = "\n".join(lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip("\n")


def line_is_portable(line: str, *, sender: str = "", brand: str = "", product: str = "") -> bool:
    """True si la línea no nombra empresas/productos ajenos a la campaña actual."""
    return not _has_unknown_proper_names(line or "", _known_words((sender, brand, product)), sender)


def _hash_int(seed: str) -> int:
    import hashlib

    return int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12], 16)


def is_variant_turn(prospect_id: object, seed: str) -> bool:
    """
    1 de cada 10 prospectos recibe una variante leve de la estructura del SDR (9 de cada 10, literal).
    Con ids consecutivos (una campaña) la proporción es exacta.
    """
    try:
        pid = int(prospect_id)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        pid = None
    if pid is not None and pid > 0:
        return (pid + _hash_int(f"{seed}|offset")) % 10 >= STYLE_SHARE_PER_10
    return _hash_int(f"{seed}|{prospect_id}") % 10 >= STYLE_SHARE_PER_10


_VARIANT_SWAPS: tuple[tuple[str, str], ...] = (
    (r"te escribo por", "te contacto por"),
    (r"te contacto por", "te escribo por"),
    (r"me pareci[oó] que", "pensé que"),
    (r"me gustar[ií]a", "me encantaría"),
    (r"me encantar[ií]a", "me gustaría"),
    (r"si estoy en lo correcto", "si no me equivoco"),
    (r"¿c[oó]mo est[aá]s\?", "¿cómo va?"),
    (r"¿c[oó]mo va\?", "¿cómo estás?"),
    (r"les puede servir", "les podría servir"),
    (r"les podr[ií]a servir", "les puede servir"),
    (r"la semana pr[oó]xima", "la semana que viene"),
    (r"la semana que viene", "la semana próxima"),
    (r"reuni[oó]n breve", "charla breve"),
    (r"charla breve", "reunión breve"),
    (r"un espacio", "un rato"),
    (r"te escrib[ií] la semana pasada", "te había escrito la semana pasada"),
    (r"saludos,", "un saludo,"),
    (r"nosotros ofrecemos", "ofrecemos"),
)

_VARIANT_CTAS = (
    "¿Te parece si coordinamos una charla breve la semana que viene?",
    "¿Tenés un rato esta semana o la próxima para verlo?",
    "¿Te sirve que lo charlemos 15 minutos la semana que viene?",
)


def _match_case(original: str, replacement: str) -> str:
    if original[:1].isupper() or (original[:1] == "¿" and original[1:2].isupper()):
        if replacement.startswith("¿"):
            return "¿" + replacement[1:2].upper() + replacement[2:]
        return replacement[:1].upper() + replacement[1:]
    return replacement


def vary_seller_template(text: str, seed: str, *, max_changes: int = 2) -> str:
    """
    Variante leve de la estructura del SDR: mismo orden y contenido, con 1–2 frases cambiadas
    por sinónimos. Si ninguna frase aplica, cambia solo la pregunta de cierre.
    """
    out = text or ""
    found: list[tuple[re.Match[str], str]] = []
    for pat, rep in _VARIANT_SWAPS:
        m = re.search(pat, out, re.I)
        if m:
            found.append((m, rep))
    chosen: list[tuple[re.Match[str], str]] = []
    if found:
        start = _hash_int(f"{seed}|swap") % len(found)
        for i in range(len(found)):
            m, rep = found[(start + i) % len(found)]
            if any(m.start() < c.end() and c.start() < m.end() for c, _ in chosen):
                continue
            chosen.append((m, rep))
            if len(chosen) >= max_changes:
                break
    if chosen:
        for m, rep in sorted(chosen, key=lambda x: x[0].start(), reverse=True):
            out = out[: m.start()] + _match_case(m.group(0), rep) + out[m.end():]
        return out
    lines = out.split("\n")
    for i in range(len(lines) - 1, -1, -1):
        if "?" in lines[i]:
            q_start = lines[i].rfind("¿")
            cta = _VARIANT_CTAS[_hash_int(f"{seed}|cta") % len(_VARIANT_CTAS)]
            lines[i] = (lines[i][:q_start] + cta) if q_start > 0 else cta
            return "\n".join(lines)
    return out
