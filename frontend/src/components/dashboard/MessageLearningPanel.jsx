import { useState } from 'react'
import { FunnelEmpty, FunnelFootnote, channelStyle, pctLabel } from './funnelInsightUi.jsx'

function templateLabel(key) {
  const m = /-(\d{2})$/.exec(String(key || ''))
  return m ? `Plantilla ${Number(m[1])}` : String(key || 'Plantilla')
}

function ArmRow({ arm, accent }) {
  const [open, setOpen] = useState(false)
  return (
    <li
      className={[
        'rounded-lg border bg-white px-2.5 py-1.5',
        arm.preferred ? 'border-nx-brand/30' : 'border-nx-border/70',
      ].join(' ')}
    >
      <button
        type="button"
        className="flex w-full items-center gap-2 text-left"
        onClick={() => setOpen((v) => !v)}
      >
        <span className="min-w-0 flex-1 truncate text-xs font-medium text-nx-ink">
          {templateLabel(arm.key)}
          {arm.preferred ? (
            <span className="ml-1.5 rounded bg-nx-brand/10 px-1 py-px text-[9px] font-bold text-nx-brand">
              Nexus la prioriza
            </span>
          ) : null}
        </span>
        <span className="shrink-0 text-[10px] tabular-nums text-nx-muted">{arm.sent} env.</span>
        <span className={`shrink-0 text-[11px] tabular-nums ${accent.text}`} title="Responden">
          {pctLabel(arm.reply_rate)}
        </span>
        <span className="shrink-0 text-[11px] font-semibold tabular-nums text-nx-ink" title="Interesados">
          {pctLabel(arm.interest_rate)}
        </span>
        <span className="shrink-0 text-[11px] tabular-nums text-nx-muted" title="Reuniones">
          {arm.meetings} reu.
        </span>
      </button>
      {open && arm.preview ? (
        <div className="mt-1.5 space-y-1">
          {Array.isArray(arm.traits) && arm.traits.length ? (
            <p className="text-[10px] text-nx-subtle">Estructura: {arm.traits.join(' · ')}</p>
          ) : null}
          <p className="whitespace-pre-line rounded bg-zinc-50 px-2 py-1.5 text-[11px] leading-relaxed text-nx-muted">
            {arm.preview}
          </p>
        </div>
      ) : null}
    </li>
  )
}

function liftLabel(lift) {
  const n = Number(lift) || 0
  return `${n.toLocaleString('es-AR', { maximumFractionDigits: 1 })}x`
}

function StructureInsights({ insights }) {
  if (!Array.isArray(insights) || insights.length === 0) return null
  return (
    <ul className="mb-1.5 space-y-1">
      {insights.map((i) => (
        <li
          key={i.trait}
          className="rounded-lg border border-emerald-200 bg-emerald-50/60 px-2.5 py-1.5 text-[11px] text-emerald-900"
        >
          <span className="font-semibold">{i.trait_label}:</span> {i.value_label} rinde {liftLabel(i.lift)} más que{' '}
          {i.other_label}{' '}
          <span className="text-emerald-800/80">
            (interesados {pctLabel(i.interest_rate)} vs {pctLabel(i.other_interest_rate)} · responden{' '}
            {pctLabel(i.reply_rate)} vs {pctLabel(i.other_reply_rate)} · {i.sent + i.other_sent} envíos)
          </span>
        </li>
      ))}
    </ul>
  )
}

function statusLabel(ch) {
  const who = ch.kind === 'fu' ? 'seguimientos' : 'primeros mensajes'
  if (ch.status === 'priorizando') return `Priorizando ${templateLabel(ch.preferred_key)} (7 de cada 10 ${who})`
  if (ch.status === 'priorizando_estructura') {
    const top = (ch.structure_insights || [])[0]
    return top
      ? `Priorizando plantillas con «${top.value_label}» (7 de cada 10 ${who})`
      : 'Priorizando la estructura que mejor rinde'
  }
  return 'Aprendiendo — reparte parejo hasta tener datos suficientes'
}

/**
 * «Qué está funcionando»: plantillas y estructura por canal (primer mensaje y seguimientos).
 * @param {{ rows?: Array<Record<string, any>>, className?: string }} props
 */
export function MessageLearningPanel({ rows = [], className = '' }) {
  const data = Array.isArray(rows) ? rows : []
  if (data.length === 0) {
    return (
      <FunnelEmpty>
        Todavía no hay mensajes enviados para comparar. Nexus empieza a priorizar cuando una plantilla junta al
        menos 15 envíos y 2 interesados, o cuando una estructura (cierre, largo, nombrar la empresa) rinde
        claramente más que otra.
      </FunnelEmpty>
    )
  }
  return (
    <div className={['space-y-3', className].filter(Boolean).join(' ')}>
      {data.map((ch) => {
        const accent = channelStyle(ch.channel)
        return (
          <section key={`${ch.market}-${ch.channel}-${ch.kind || 'cold'}`}>
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <span className={`rounded px-1.5 py-px text-[10px] font-semibold ${accent.soft} ${accent.text}`}>
                {ch.channel_label}
                {ch.market === 'b2c' ? ' · B2C' : ''}
                {` · ${ch.kind_label || 'Primer mensaje'}`}
              </span>
              <span className="text-[11px] text-nx-muted">
                {statusLabel(ch)}
                {` · ${ch.total_sent} envíos · ${ch.templates_tested} plantillas`}
                {ch.discarded ? ` · ${ch.discarded} descartadas` : ''}
              </span>
            </div>
            <StructureInsights insights={ch.structure_insights} />
            <ul className="grid gap-1.5">
              {(ch.arms || []).map((arm) => (
                <ArmRow key={arm.key} arm={arm} accent={accent} />
              ))}
            </ul>
          </section>
        )
      })}
      <FunnelFootnote>
        Columnas: envíos · responden · interesados · reuniones. «No me interesa» no suma. Tocá una plantilla para ver
        el texto y su estructura. Se descartan las que llevan 25+ envíos sin ninguna respuesta. A un mismo prospecto
        nunca se le repite una plantilla en el mismo canal.
      </FunnelFootnote>
    </div>
  )
}
