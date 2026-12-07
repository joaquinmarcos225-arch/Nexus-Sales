"""Reconciliación de estado DB ↔ motor Go (errores temporales vs definitivos)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.models.whatsapp_meow import WhatsappMeowSession


def classify_engine_error(exc: Exception) -> str:
    """Retorna ``definitive`` o ``transient``."""
    text = str(exc).lower()
    if "403" in text or "forbidden" in text or "tenant mismatch" in text:
        return "definitive"
    if "404" in text or "not found" in text or "session not found" in text:
        return "definitive"
    if "401" in text or "unauthorized" in text:
        return "definitive"
    if "405" in text or "410" in text:
        return "definitive"
    if "not connected" in text or "session not connected" in text:
        return "definitive"
    if "connection refused" in text or "connecterror" in text:
        return "transient"
    if "timeout" in text or "timed out" in text:
        return "transient"
    if "whatsapp meow 5" in text or "whatsapp meow 502" in text:
        return "transient"
    if "whatsapp meow 503" in text:
        return "transient"
    return "transient"


def apply_sync_failure(row: WhatsappMeowSession, exc: Exception) -> None:
    """Actualiza fila cuando no se pudo sincronizar con Go (sin borrar credenciales en Go)."""
    kind = classify_engine_error(exc)
    now = datetime.now(UTC)
    msg = str(exc).strip()[:500] or "Error de sincronización con motor WhatsApp"

    if kind == "definitive":
        if row.status in ("connected", "connecting", "qr_ready", "pending_qr"):
            row.status = "disconnected"
            row.last_error = (
                "La sesión ya no está en el motor WhatsApp "
                "(reinicio del servicio o sesión expirada). Volvé a conectar con QR."
            )
            if row.disconnected_at is None:
                row.disconnected_at = now
        return

    # Transitorio: no afirmar conexión activa si no pudimos verificar.
    if row.status == "connected":
        row.status = "error"
        row.last_error = f"Sincronización temporal fallida: {msg}"
    elif row.status in ("pending_qr", "qr_ready", "connecting"):
        row.last_error = f"Motor WhatsApp no disponible: {msg}"
