"""Export CSV de funnels de analytics."""

from __future__ import annotations

import csv
import io
from typing import Any


def _write_section(buf: io.StringIO, title: str, headers: list[str], rows: list[dict[str, Any]]) -> None:
    buf.write(f"# {title}\n")
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([row.get(h, "") for h in headers])
    buf.write("\n")


def build_analytics_funnels_csv(
    *,
    channel_funnel: list[dict[str, Any]],
    sequence_step_funnel: list[dict[str, Any]],
    variant_funnel: list[dict[str, Any]],
) -> str:
    buf = io.StringIO()
    buf.write("# Nexus Sales · export analytics funnels\n\n")
    _write_section(
        buf,
        "channel_funnel",
        [
            "channel",
            "label",
            "messages_sent",
            "prospects_contacted",
            "prospects_replied",
            "prospects_interested",
            "meetings",
            "reply_rate",
            "interest_rate",
            "meeting_rate",
        ],
        channel_funnel,
    )
    _write_section(
        buf,
        "sequence_step_funnel",
        [
            "day",
            "label",
            "channel",
            "channel_label",
            "touches_sent",
            "prospects_replied",
            "prospects_interested",
            "meetings",
            "reply_rate",
            "interest_rate",
            "meeting_rate",
        ],
        sequence_step_funnel,
    )
    _write_section(
        buf,
        "variant_funnel",
        [
            "variant_key",
            "label",
            "channel",
            "channel_label",
            "structure_variant",
            "touches_sent",
            "prospects_replied",
            "prospects_interested",
            "meetings",
            "reply_rate",
            "interest_rate",
            "meeting_rate",
        ],
        variant_funnel,
    )
    return buf.getvalue()
