from pathlib import Path

path = Path(__file__).resolve().parents[1] / "app" / "auth" / "deps.py"
text = path.read_text(encoding="utf-8")
start = text.index("def _connection_alerts(")
end = text.index("\ndef _plan_payment_alerts(")
new = '''def _connection_alerts(user: User, db: Session | None) -> list[dict]:
    """Canales caídos o nunca conectados — cartel arriba en Nexus con CTA a Integraciones."""
    if db is None:
        return []
    from sqlalchemy import select

    from app.models.connected_account import ConnectedAccount
    from app.models.enums import IntegrationStatus
    from app.models.mailbox_health import MailboxHealth

    alerts: list[dict] = []
    try:
        alerts.extend(_plan_payment_alerts(user, db))
    except Exception:
        pass

    integ_url = "/configuracion/integraciones"
    try:
        rows = db.scalars(
            select(ConnectedAccount).where(
                ConnectedAccount.company_id == int(user.company_id),
                ConnectedAccount.user_id == int(user.id),
            )
        ).all()
        by_prov = {str(r.provider or "").lower(): r for r in rows}
        gmail = by_prov.get("gmail")
        calendar = by_prov.get("google_calendar")
        gmail_ok = bool(
            gmail is not None
            and str(gmail.status or "").lower() == IntegrationStatus.connected.value
        )
        calendar_ok = bool(
            calendar is not None
            and str(calendar.status or "").lower() == IntegrationStatus.connected.value
        )
    except Exception:
        gmail_ok = False
        calendar_ok = False

    try:
        health = db.scalars(select(MailboxHealth).where(MailboxHealth.seller_id == user.id)).first()
    except Exception:
        health = None
    gmail_dropped = bool(health is not None and health.gmail_down_since is not None)

    if gmail_dropped or not gmail_ok or not calendar_ok:
        missing: list[str] = []
        if not gmail_ok or gmail_dropped:
            missing.append("Gmail")
        if not calendar_ok:
            missing.append("Calendar")
        if gmail_dropped and gmail_ok:
            title = "Tu Gmail se desconectó"
            detail = "Los mails de tus secuencias van frenados hasta que vuelvas a conectar Google."
            action = "Reconectar"
        else:
            title = f"{' · '.join(missing)} desconectado"
            detail = "Conectalo para mandar mails y agendar reuniones desde Nexus."
            action = "Conectar"
        alerts.append(
            {
                "key": "google_channels",
                "tone": "warn",
                "title": title,
                "detail": detail,
                "action_label": action,
                "action_url": integ_url,
            }
        )

    wa_ok = False
    try:
        from app.models.whatsapp_meow import WhatsappMeowSession

        wa_ok = (
            db.scalars(
                select(WhatsappMeowSession).where(
                    WhatsappMeowSession.company_id == int(user.company_id),
                    WhatsappMeowSession.user_id == int(user.id),
                    WhatsappMeowSession.status == "connected",
                )
            ).first()
            is not None
        )
    except Exception:
        wa_ok = False
    if not wa_ok:
        alerts.append(
            {
                "key": "whatsapp_channel",
                "tone": "warn",
                "title": "WhatsApp desconectado",
                "detail": "Vinculá tu número para enviar y responder por WhatsApp.",
                "action_label": "Conectar",
                "action_url": integ_url,
            }
        )

    return alerts

'''
path.write_text(text[:start] + new + text[end:], encoding="utf-8")
print("patched", path)
