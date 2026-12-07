import {
  FunnelBestBanner,
  FunnelCardStack,
  FunnelEmpty,
  FunnelFootnote,
  FunnelMetricCard,
  channelStyle,
} from './funnelInsightUi.jsx'

/**
 * Funnel por canal: nombre + % + barra.
 * @param {{ rows?: Array<Record<string, unknown>>, className?: string }} props
 */
export function ChannelFunnelTable({ rows = [], className = '' }) {
  const data = Array.isArray(rows) ? rows : []
  if (data.length === 0) {
    return (
      <FunnelEmpty>Todavía no hay envíos suficientes para comparar canales.</FunnelEmpty>
    )
  }

  let bestKey = null
  let best = null
  for (const row of data) {
    const contacted = Number(row.prospects_contacted) || 0
    if (contacted < 3) continue
    const score = Number(row.reply_rate) || 0
    if (!best || score > best.score) {
      best = {
        key: String(row.channel),
        label: row.label || row.channel,
        score,
      }
      bestKey = String(row.channel)
    }
  }

  const sorted = [...data].sort((a, b) => {
    const ra = Number(a.reply_rate) || 0
    const rb = Number(b.reply_rate) || 0
    if (rb !== ra) return rb - ra
    return (Number(b.prospects_contacted) || 0) - (Number(a.prospects_contacted) || 0)
  })

  return (
    <div className={className}>
      {best ? (
        <FunnelBestBanner
          title={best.label}
          score={best.score}
          mode="reply"
        />
      ) : null}
      <FunnelCardStack>
        {sorted.map((row) => {
          const ch = String(row.channel || '')
          const isBest = bestKey != null && ch === bestKey
          return (
            <FunnelMetricCard
              key={ch || String(row.label)}
              accent={channelStyle(ch)}
              title={row.label || ch || 'Canal'}
              rate={row.reply_rate}
              isBest={isBest}
            />
          )
        })}
      </FunnelCardStack>
      <FunnelFootnote>
        Reply y reunión se atribuyen al último inbound de ese canal.
      </FunnelFootnote>
    </div>
  )
}
