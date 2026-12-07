import {
  FunnelBestBanner,
  FunnelCardStack,
  FunnelEmpty,
  FunnelFootnote,
  FunnelMetricCard,
  channelStyle,
} from './funnelInsightUi.jsx'

/**
 * Funnel por día/toque — compacto.
 * @param {{ rows?: Array<Record<string, unknown>>, className?: string }} props
 */
export function SequenceStepFunnelTable({ rows = [], className = '' }) {
  const data = Array.isArray(rows) ? rows : []
  if (data.length === 0) {
    return (
      <FunnelEmpty>
        Todavía no hay toques de secuencia suficientes para comparar pasos.
      </FunnelEmpty>
    )
  }

  let bestKey = null
  let best = null
  for (const row of data) {
    const sent = Number(row.touches_sent) || 0
    const meetings = Number(row.meetings) || 0
    if (sent < 3) continue
    const score = meetings > 0 ? Number(row.meeting_rate) : Number(row.reply_rate)
    if (!best || score > best.score) {
      best = {
        key: String(row.day),
        label: row.label || `Día ${row.day}`,
        channel: row.channel_label || row.channel,
        score,
        meetings,
      }
      bestKey = String(row.day)
    }
  }

  const sorted = [...data].sort((a, b) => (Number(a.day) || 0) - (Number(b.day) || 0))

  return (
    <div className={className}>
      {best ? (
        <FunnelBestBanner
          title={best.label}
          subtitle={best.channel || undefined}
          score={best.score}
          mode={best.meetings > 0 ? 'meeting' : 'reply'}
          basis="enviados"
        />
      ) : null}
      <FunnelCardStack className="sm:grid-cols-2">
        {sorted.map((row) => {
          const dayKey = String(row.day)
          const ch = String(row.channel || '')
          const isBest = bestKey != null && dayKey === bestKey
          return (
            <FunnelMetricCard
              key={`day-${dayKey}`}
              accent={channelStyle(ch)}
              title={row.label || `Día ${row.day}`}
              meta={row.channel_label || row.channel || undefined}
              rate={row.reply_rate}
              isBest={isBest}
            />
          )
        })}
      </FunnelCardStack>
      <FunnelFootnote>
        Reply atribuido al último toque enviado antes del inbound.
      </FunnelFootnote>
    </div>
  )
}
