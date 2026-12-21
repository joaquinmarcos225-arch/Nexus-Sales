/**
 * Piezas visuales compartidas para funnels de canal / paso / variante.
 * Compacto: nombre + % + barra fina.
 */

export function pctLabel(rate) {
  if (rate == null || Number.isNaN(Number(rate))) return '—'
  return `${(Number(rate) * 100).toFixed(1)}%`
}

export function pctNumber(rate) {
  const n = Number(rate)
  if (!Number.isFinite(n) || n < 0) return 0
  return Math.min(100, n * 100)
}

/** Colores de relleno para gráficos (rosca, etc.) */
const CHANNEL_CHART_FILL = {
  email: '#EA4335',
  linkedin: '#0A66C2',
  whatsapp: '#25D366',
}

const CHANNEL_STYLE = {
  email: {
    bar: 'bg-[#EA4335]',
    soft: 'bg-[#EA4335]/10',
    text: 'text-[#B3261E]',
  },
  linkedin: {
    bar: 'bg-[#0A66C2]',
    soft: 'bg-[#0A66C2]/10',
    text: 'text-[#0A66C2]',
  },
  whatsapp: {
    bar: 'bg-[#25D366]',
    soft: 'bg-[#25D366]/15',
    text: 'text-[#128C7E]',
  },
  call: {
    bar: 'bg-violet-600',
    soft: 'bg-violet-50',
    text: 'text-violet-800',
  },
}

const FALLBACK_STYLE = {
  bar: 'bg-nx-brand',
  soft: 'bg-nx-brand/10',
  text: 'text-nx-brand',
}

function normalizeChannelKey(channel) {
  const key = String(channel || '')
    .trim()
    .toLowerCase()
  if (key === 'mail' || key === 'e-mail') return 'email'
  return key
}

export function channelChartFill(channel, fallback = '#64748b') {
  return CHANNEL_CHART_FILL[normalizeChannelKey(channel)] || fallback
}

export function channelStyle(channel) {
  const key = normalizeChannelKey(channel)
  return CHANNEL_STYLE[key] || FALLBACK_STYLE
}

/**
 * @param {{
 *   title: string,
 *   subtitle?: string,
 *   score?: number,
 *   mode?: 'reply' | 'meeting',
 *   basis?: 'contactados' | 'enviados',
 * }} props
 */
export function FunnelBestBanner({
  title,
  subtitle,
  score,
  mode = 'reply',
  basis = 'contactados',
}) {
  if (!title) return null
  const scoreTxt =
    score != null && Number.isFinite(Number(score))
      ? `${(Number(score) * 100).toFixed(1)}%`
      : null
  const who = basis === 'enviados' ? 'enviados' : 'contactados'
  const modeLabel =
    mode === 'meeting' ? `de ${who} agendan reunión` : `de ${who} responden`

  return (
    <div className="mb-2.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 rounded-lg border border-nx-brand/15 bg-nx-brand/[0.04] px-2.5 py-1.5">
      <span className="inline-flex items-center rounded bg-nx-brand px-1.5 py-px text-[9px] font-bold uppercase tracking-wide text-white">
        Mejor
      </span>
      <p className="min-w-0 text-xs text-nx-ink">
        <span className="font-semibold">{title}</span>
        {subtitle ? <span className="text-nx-muted"> · {subtitle}</span> : null}
        {scoreTxt ? (
          <span className="text-nx-muted">
            {' '}
            · <span className="font-semibold tabular-nums text-nx-ink">{scoreTxt}</span> {modeLabel}
          </span>
        ) : null}
      </p>
    </div>
  )
}

/**
 * @param {{
 *   accent?: ReturnType<typeof channelStyle>,
 *   title: string,
 *   meta?: string,
 *   rate: number | null | undefined,
 *   isBest?: boolean,
 * }} props
 */
export function FunnelMetricCard({ accent, title, meta, rate, isBest = false }) {
  const style = accent || FALLBACK_STYLE
  const width = pctNumber(rate)

  return (
    <article
      className={[
        'relative overflow-hidden rounded-lg border bg-white px-2.5 py-1.5',
        isBest ? 'border-nx-brand/30' : 'border-nx-border/70',
      ].join(' ')}
    >
      <div className={`absolute inset-y-0 left-0 w-0.5 ${style.bar}`} aria-hidden />
      <div className="flex items-center gap-2 pl-1.5">
        <div className="min-w-0 flex-1">
          <div className="flex min-w-0 items-center gap-1.5">
            <h3 className="truncate text-xs font-medium text-nx-ink">{title}</h3>
            {meta ? (
              <span className={`shrink-0 rounded px-1 py-px text-[9px] font-semibold ${style.soft} ${style.text}`}>
                {meta}
              </span>
            ) : null}
            {isBest ? (
              <span className="shrink-0 rounded bg-nx-brand/10 px-1 py-px text-[9px] font-bold text-nx-brand">
                Top
              </span>
            ) : null}
          </div>
          <div className="mt-1 h-1 overflow-hidden rounded-full bg-zinc-100">
            <div
              className={`h-full rounded-full ${style.bar}`}
              style={{ width: `${width}%` }}
            />
          </div>
        </div>
        <p className={`shrink-0 text-sm font-semibold tabular-nums leading-none ${style.text}`}>
          {pctLabel(rate)}
        </p>
      </div>
    </article>
  )
}

export function FunnelEmpty({ children }) {
  return <p className="text-xs text-nx-muted">{children}</p>
}

export function FunnelFootnote({ children }) {
  return <p className="mt-2 text-[10px] leading-relaxed text-nx-muted">{children}</p>
}

export function FunnelCardStack({ children, className = '' }) {
  return <div className={['grid gap-1.5', className].filter(Boolean).join(' ')}>{children}</div>
}
