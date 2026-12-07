import {
  FunnelBestBanner,
  FunnelCardStack,
  FunnelEmpty,
  FunnelFootnote,
  FunnelMetricCard,
  channelStyle,
} from './funnelInsightUi.jsx'

/**
 * Funnel A/B de variantes — compacto.
 * @param {{ rows?: Array<Record<string, unknown>>, className?: string }} props
 */
export function VariantFunnelTable({ rows = [], className = '' }) {
  const data = Array.isArray(rows) ? rows : []
  if (data.length === 0) {
    return (
      <FunnelEmpty>
        Todavía no hay envíos con variante registrada. Los toques nuevos ya guardan la plantilla A/B.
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
        key: String(row.variant_key),
        label: row.label || row.variant_key,
        score,
        meetings,
      }
      bestKey = String(row.variant_key)
    }
  }

  const sorted = [...data].sort((a, b) => (Number(b.reply_rate) || 0) - (Number(a.reply_rate) || 0))

  return (
    <div className={className}>
      {best ? (
        <FunnelBestBanner
          title={best.label}
          score={best.score}
          mode={best.meetings > 0 ? 'meeting' : 'reply'}
          basis="enviados"
        />
      ) : null}
      <FunnelCardStack>
        {sorted.map((row) => {
          const key = String(row.variant_key)
          const isBest = bestKey != null && key === bestKey
          const title = row.label || row.variant_key || 'Variante'
          const metaParts = [
            row.channel_label || row.channel,
            row.structure_variant ? `est. ${row.structure_variant}` : null,
          ].filter(Boolean)
          return (
            <FunnelMetricCard
              key={key}
              accent={channelStyle(row.channel)}
              title={title}
              meta={metaParts.join(' · ') || undefined}
              rate={row.reply_rate}
              isBest={isBest}
            />
          )
        })}
      </FunnelCardStack>
      <FunnelFootnote>
        Reply atribuido al último toque con plantilla registrada antes del inbound.
      </FunnelFootnote>
    </div>
  )
}
