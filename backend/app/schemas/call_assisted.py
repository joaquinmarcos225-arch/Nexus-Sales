"""Cola manual de llamadas (sin automatización)."""

from __future__ import annotations

from pydantic import BaseModel


class CallAssistTaskRead(BaseModel):
    prospect_id: int
    prospect_name: str
    company_name: str | None = None
    role: str | None = None
    phone_display: str
    phone_tel: str
    brief: str | None = None
    assist_status: str = "pending"
    sequence_group: str | None = None
    sequence_day: int | None = None


class CallAssistQueueRead(BaseModel):
    campaign_id: int
    tasks: list[CallAssistTaskRead]
    total_pending: int = 0


class CallAssistMarkDoneRead(BaseModel):
    ok: bool = True
    detail: str = ""
    assist_status: str = "done"
