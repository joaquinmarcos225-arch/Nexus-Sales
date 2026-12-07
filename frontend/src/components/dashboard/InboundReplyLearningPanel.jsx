import { FunnelEmpty, FunnelFootnote, channelStyle, pctLabel } from './funnelInsightUi.jsx'

function capitalize(s) {
  const t = String(s || '')
  return t ? t[0].toUpperCase() + t.slice(1) : t
}

/**
 * «Respuestas a inbound»: qué forma de responder hizo avanzar la conversación, por canal y situación.
 * @param {{ rows?: Array<Record<string, any>>, className?: string }} props
 */
export function InboundReplyLearningPanel({ rows = [], className = '' }) {
  const data = Array.isArray(rows) ? rows : []
  if (data.length === 0) {
    return (
      <FunnelEmpty>
        Todavía no hay suficientes respuestas a inbound para comparar. Nexus saca conclusiones cuando una forma de
        responder junta al menos 8 casos y 3 conversaciones que avanzaron a reunión.
      </FunnelEmpty>
    )
  }
  return (
    <div className={['space-y-3', className].filter(Boolean).join(' ')}>
      {data.map((row) => {
        const accent = channelStyle(row.channel)
        return (
          <section key={`${row.channel}-${row.situation}`}>
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <span className={`rounded px-1.5 py-px text-[10px] font-semibold ${accent.soft} ${accent.text}`}>
                {row.channel_label}
              </span>
              <span className="text-[11px] text-nx-muted">
                Cuando el prospecto {row.situation_label} · {row.samples} respuestas · avanzó{' '}
                {pctLabel(row.advance_rate)}
              </span>
            </div>
            {(row.insights || []).length ? (
              <ul className="space-y-1">
                {row.insights.map((i) => (
                  <li
                    key={i.trait}
                    className="rounded-lg border border-emerald-200 bg-emerald-50/60 px-2.5 py-1.5 text-[11px] text-emerald-900"
                  >
                    <span className="font-semibold">{capitalize(i.value_label)}</span> avanzó a reunión{' '}
                    {pctLabel(i.advance_rate)} vs {pctLabel(i.other_advance_rate)} de «{i.other_label}»{' '}
                    <span className="text-emerald-800/80">({i.n + i.other_n} casos)</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[11px] text-nx-subtle">Aprendiendo — todavía sin diferencias claras.</p>
            )}
          </section>
        )
      })}
      <FunnelFootnote>
        «Avanzó» = después de nuestra respuesta se agendó reunión o el prospecto pidió agendar. La IA usa esto como
        criterio de forma al responder a otros prospectos en la misma situación; nunca recibe el texto de otras
        conversaciones, así que no copia frases.
      </FunnelFootnote>
    </div>
  )
}
