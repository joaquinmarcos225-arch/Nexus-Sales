"""Cola Mail — notificación de mails enviados (no acciones de envío)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class MailQueueItemRead(BaseModel):
    outreach_message_id: int
    prospect_id: int
    prospect_name: str
    company_name: str | None = None
    email: str | None = None
    subject: str = ""
    body: str = ""
    sent_at: datetime
    gmail_message_id: str | None = None
    gmail_web_link: str | None = None
    kind: str = Field(
        default="sent",
        description="sent = Nexus escribió primero · reply = Nexus respondió · inbound = el prospecto escribió",
    )


class MailPendingItemRead(BaseModel):
    prospect_id: int
    prospect_name: str
    company_name: str | None = None
    email: str | None = None
    subject: str = ""
    body: str = ""
    sequence_day: int | None = None


class MailQueueDayBucket(BaseModel):
    day_offset: int = 0
    label: str = "Hoy"
    actionable: bool = True
    limit: int = 0
    scheduled: int = 0
    items: list[MailPendingItemRead] = Field(default_factory=list)


class MailboxDomainIssue(BaseModel):
    key: str
    title: str
    fix: str


class MailboxDomainRead(BaseModel):
    domain: str | None = None
    ok: bool = True
    personal: bool = False
    issues: list[MailboxDomainIssue] = Field(default_factory=list)


class MailboxStatusRead(BaseModel):
    """Cuidado de la casilla Gmail del SDR (cupo de hoy y por qué)."""

    cap_today: int = 0
    base_limit: int = 0
    sent_24h: int = 0
    ramping: bool = False
    ramp_day: int | None = None
    brake_level: int = 0
    brake_reason: str | None = None
    bounces_24h: int = 0
    gap_minutes: float = 0
    domain: MailboxDomainRead | None = None
    gmail_disconnected: bool = False


class MailQueueRead(BaseModel):
    campaign_id: int
    items: list[MailQueueItemRead] = Field(default_factory=list)
    total: int = 0
    limit: int = 0
    remaining_today: int = 0
    pending_total: int = 0
    days: list[MailQueueDayBucket] = Field(default_factory=list)
    mailbox: MailboxStatusRead | None = None
