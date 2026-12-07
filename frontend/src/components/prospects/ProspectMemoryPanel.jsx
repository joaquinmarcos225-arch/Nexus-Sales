import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { fetchProspectConversationWorkspace } from '../../utils/api.js'
import { formatLocalDateTime } from '../../utils/instantFormat.js'
import {
  buildFirmographyRows,
  parseIntentSignals,
  provenanceTone,
} from '../../utils/prospectFirmography.js'
import { IntentSignals } from './IntentSignals.jsx'
import { ProspectIcpChecklist } from '../campaigns/ProspectIcpChecklist.jsx'
import { prospectChannelAvailability } from '../../utils/prospectStoredChannels.js'
import {
  commercialStateBadgeClass,
  commercialStateLabel,
} from '../../utils/commercialUi.js'
import {
  conversationStateBadgeClass,
  conversationStateLabel,
  stripChannelMarker,
} from '../../utils/conversationUi.js'

const CHANNEL_LABELS = {
  email: 'Email',
  linkedin: 'LinkedIn',
  whatsapp: 'WhatsApp',
  call: 'Llamada',
}

const INTEREST_LABELS = {
  low: 'bajo',
  medium: 'medio',
  high: 'alto',
}

function clip(text, n = 220) {
  const raw = String(text || '').replace(/\s+/g, ' ').trim()
  if (!raw) return ''
  if (raw.length <= n) return raw
  return `${raw.slice(0, n - 1).trim()}…`
}

function channelLabel(channel) {
  const key = String(channel || '').toLowerCase()
  return CHANNEL_LABELS[key] || channel || '—'
}

function initials(name) {
  const parts = String(name || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
  const letters = parts.map((p) => p[0]?.toUpperCase()).join('')
  return letters || '?'
}

function displayCompany(name) {
  const s = String(name || '').trim()
  if (!s || s === '—' || /^empresa$/i.test(s) || /^n\/?a$/i.test(s)) return ''
  return s
}

function isInbound(m) {
  if (!m) return false
  if (String(m.direction || '').toLowerCase() === 'inbound') return true
  return String(m.sender_type || '').toLowerCase() === 'prospect'
}

function isOutboundMsg(m) {
  if (!m) return false
  if (String(m.channel || '').toLowerCase() === 'call') return false
  if (String(m.direction || '').toLowerCase() === 'outbound') return true
  const sender = String(m.sender_type || '').toLowerCase()
  return Boolean(sender) && sender !== 'prospect'
}

function stampOf(value) {
  const raw = value || ''
  if (!raw) return ''
  if (typeof raw === 'string') return raw
  try {
    return new Date(raw).toISOString()
  } catch {
    return String(raw)
  }
}

function lastExchange(messages, turns) {
  const rows = Array.isArray(messages) ? messages : []
  let lastIn = [...rows].reverse().find(isInbound) || null
  let lastOut = lastIn
    ? [...rows]
        .reverse()
        .find((m) => isOutboundMsg(m) && stampOf(m.created_at) <= stampOf(lastIn.created_at))
    : [...rows].reverse().find(isOutboundMsg) || null

  if (!lastIn) {
    const turn = [...(Array.isArray(turns) ? turns : [])]
      .reverse()
      .find((t) => String(t?.inbound_text || '').trim())
    if (turn) {
      lastIn = {
        message: turn.inbound_text,
        channel: turn.channel || null,
        created_at: turn.inbound_at || null,
      }
    }
  }
  if (!lastOut) {
    lastOut = [...rows].reverse().find(isOutboundMsg) || null
  }
  return { lastOut, lastIn }
}

function lastTouchFromProspect(prospect) {
  const inbound = prospect?.last_inbound_at || ''
  const outbound = prospect?.last_outbound_at || ''
  const follow = prospect?.last_followup_at || ''
  const stamp = prospect?.last_touch_at || inbound || outbound || follow
  if (!stamp) return null
  let direction = null
  if (inbound && (!outbound || inbound >= outbound)) direction = 'inbound'
  else if (outbound) direction = 'outbound'
  return { at: stamp, direction }
}

function parseSummaryBlob(text) {
  const raw = String(text || '')
  if (!raw.trim()) return null
  const interest = raw.match(/Interés\s+(alto|medio|bajo)/i)?.[1]?.toLowerCase() || ''
  const promise = raw.match(/Promesa del prospecto:\s*([^.]+\.?)/i)?.[1]?.trim() || ''
  const next = raw.match(/Próximo paso:\s*(.+)$/i)?.[1]?.replace(/\.$/, '').trim() || ''
  const quote = stripChannelMarker(raw.match(/«([^»]+)»/)?.[1] || '')
  const counts = raw.match(/(\d+)\s*envío.*?(\d+)\s*respuesta/i)
  return {
    interest,
    promise: stripChannelMarker(promise),
    next,
    quote,
    outbound: counts ? Number(counts[1]) : null,
    inbound: counts ? Number(counts[2]) : null,
  }
}

function interestTone(level) {
  const key = String(level || '').toLowerCase()
  if (key === 'high' || key === 'alto') return 'bg-emerald-50 text-emerald-900 ring-emerald-200'
  if (key === 'medium' || key === 'medio') return 'bg-amber-50 text-amber-950 ring-amber-200'
  return 'bg-zinc-100 text-zinc-700 ring-zinc-200'
}

function interestLabel(level) {
  const key = String(level || '').toLowerCase()
  return INTEREST_LABELS[key] || key || ''
}

function Section({ title, children }) {
  return (
    <section className="rounded-2xl border border-nx-border/80 bg-white p-4 shadow-sm">
      <h3 className="text-[11px] font-semibold uppercase tracking-[0.14em] text-nx-muted">{title}</h3>
      <div className="mt-2.5">{children}</div>
    </section>
  )
}

export function ProspectMemoryPanel({ prospect, open, onClose }) {
  const [workspace, setWorkspace] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open || !prospect?.id) {
      setWorkspace(null)
      setError('')
      return undefined
    }
    let cancelled = false
    setLoading(true)
    setError('')
    fetchProspectConversationWorkspace(prospect.id, { includeTesting: true })
      .then((ws) => {
        if (!cancelled) setWorkspace(ws)
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : String(e))
          setWorkspace(null)
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [open, prospect?.id])

  useEffect(() => {
    if (!open) return undefined
    const onKey = (ev) => {
      if (ev.key === 'Escape') onClose?.()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const exchange = useMemo(
    () => lastExchange(workspace?.messages, workspace?.turns),
    [workspace],
  )
  const channels = useMemo(() => prospectChannelAvailability(prospect), [prospect])
  const meetings = workspace?.meetings || []
  const parsedSummary = useMemo(
    () => parseSummaryBlob(workspace?.conversation_summary),
    [workspace],
  )
  const messageCounts = useMemo(() => {
    const rows = workspace?.messages || []
    const fromMsgs = {
      outbound: rows.filter(isOutboundMsg).length,
      inbound: rows.filter(isInbound).length,
    }
    if (fromMsgs.outbound || fromMsgs.inbound) return fromMsgs
    return {
      outbound: parsedSummary?.outbound ?? 0,
      inbound: parsedSummary?.inbound ?? 0,
    }
  }, [workspace, parsedSummary])
  const touch = useMemo(() => {
    if (exchange.lastIn && (!exchange.lastOut || stampOf(exchange.lastIn.created_at) >= stampOf(exchange.lastOut.created_at))) {
      return {
        at: exchange.lastIn.created_at,
        direction: 'inbound',
        channel: exchange.lastIn.channel,
      }
    }
    if (exchange.lastOut) {
      return {
        at: exchange.lastOut.created_at,
        direction: 'outbound',
        channel: exchange.lastOut.channel,
      }
    }
    const lastMsg = [...(workspace?.messages || [])].pop()
    if (lastMsg) {
      return { at: lastMsg.created_at, direction: lastMsg.direction, channel: lastMsg.channel }
    }
    return lastTouchFromProspect(prospect)
  }, [workspace, prospect, exchange])

  const firmographyRows = useMemo(() => buildFirmographyRows(prospect), [prospect])
  const intentSignalsParsed = useMemo(
    () => parseIntentSignals(prospect?.intent_signals),
    [prospect?.intent_signals],
  )
  const hasFirmographySection =
    firmographyRows.length > 0 ||
    intentSignalsParsed?.level ||
    (Array.isArray(prospect?.icp_checklist) && prospect.icp_checklist.length > 0)

  if (!open || !prospect || typeof document === 'undefined') return null

  const commercial =
    workspace?.commercial_state_label ||
    prospect.commercial_state_label ||
    commercialStateLabel(workspace?.commercial_state || prospect.commercial_state)
  const convLabel =
    workspace?.conversation_state_label ||
    conversationStateLabel(workspace?.conversation_state || prospect.conversation_state)
  const roleLine = [prospect.role, displayCompany(prospect.company_name)].filter(Boolean).join(' · ')
  const interestRaw = prospect.interest_level || parsedSummary?.interest || ''
  const interestText = interestLabel(interestRaw) || parsedSummary?.interest || ''
  const lastInQuote = clip(stripChannelMarker(exchange.lastIn?.message || parsedSummary?.quote || ''), 200)
  const promiseRaw = parsedSummary?.promise || ''
  const promise =
    promiseRaw && lastInQuote && lastInQuote.toLowerCase().includes(promiseRaw.replace(/^io:\s*/i, '').slice(0, 24).toLowerCase())
      ? ''
      : promiseRaw.replace(/^io:\s*/i, '').trim()
  const nextStep = (parsedSummary?.next || prospect.next_best_action || '').trim()
  const hasSummaryBits =
    Boolean(lastInQuote || promise || interestText || messageCounts.outbound || messageCounts.inbound)

  const panel = (
    <div className="pointer-events-none fixed inset-0 z-[90]">
      <button
        type="button"
        className="pointer-events-auto absolute inset-x-0 bottom-0 bg-nx-ink/20 top-[var(--nx-header-h,3.5rem)]"
        aria-label="Cerrar ficha"
        onClick={onClose}
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={`Ficha de ${prospect.name || 'la persona'}`}
        className="pointer-events-auto absolute right-3 bottom-3 flex w-[min(calc(100%-1.5rem),26rem)] flex-col overflow-hidden rounded-2xl border border-nx-border bg-[#f7f6f4] shadow-2xl shadow-nx-ink/20 top-[calc(var(--nx-header-h,3.5rem)+0.75rem)]"
      >
        <header className="shrink-0 border-b border-nx-border/80 bg-white px-5 py-4">
          <div className="flex items-start gap-3">
            <div className="grid size-11 shrink-0 place-items-center rounded-2xl bg-nx-ink text-sm font-semibold text-white">
              {initials(prospect.name)}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-base font-semibold tracking-tight text-nx-ink">
                {prospect.name || 'Sin nombre'}
              </p>
              {roleLine ? (
                <p className="mt-0.5 truncate text-sm text-nx-muted">{roleLine}</p>
              ) : null}
              {prospect.campaign_name ? (
                <p className="mt-1 inline-flex max-w-full truncate rounded-full bg-nx-bg px-2 py-0.5 text-[11px] font-medium text-nx-ink">
                  {prospect.campaign_name}
                </p>
              ) : null}
              <div className="mt-2 flex flex-wrap gap-1.5">
                {commercial ? (
                  <span
                    className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset ${commercialStateBadgeClass(workspace?.commercial_state || prospect.commercial_state)}`}
                  >
                    {commercial}
                  </span>
                ) : null}
                {workspace?.conversation_state ? (
                  <span
                    className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset ${conversationStateBadgeClass(workspace.conversation_state)}`}
                  >
                    {convLabel}
                  </span>
                ) : null}
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg px-2 py-1 text-lg leading-none text-nx-muted hover:bg-nx-bg hover:text-nx-ink"
              aria-label="Cerrar ficha"
            >
              ×
            </button>
          </div>
        </header>

        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4">
          {error ? <p className="text-sm text-red-600">{error}</p> : null}

          {hasFirmographySection ? (
            <Section title="Empresa e ICP">
              {firmographyRows.length ? (
                <dl className="space-y-2.5">
                  {firmographyRows.map((row) => (
                    <div key={row.id}>
                      <dt className="text-[10px] font-semibold uppercase tracking-wide text-nx-muted">
                        {row.label}
                      </dt>
                      <dd className="mt-0.5 flex flex-wrap items-center gap-1.5">
                        <span className="text-sm text-nx-ink">{row.value}</span>
                        <span
                          className={`inline-flex rounded-full px-1.5 py-0.5 text-[10px] font-medium ring-1 ring-inset ${provenanceTone(row.kind)}`}
                        >
                          {row.provenanceLabel}
                        </span>
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : null}
              <ProspectIcpChecklist prospect={prospect} />
              <div className="mt-3">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-nx-muted">
                  Señales comerciales
                </p>
                <div className="mt-1">
                  <IntentSignals signals={intentSignalsParsed} />
                </div>
              </div>
            </Section>
          ) : null}

          {meetings.length ? (
            <Section title="Reunión">
              <ul className="space-y-2">
                {meetings.map((m) => (
                  <li key={m.id} className="rounded-xl bg-emerald-50 px-3 py-2.5 ring-1 ring-emerald-100">
                    <p className="text-sm font-semibold text-emerald-950">{m.title || 'Reunión'}</p>
                    <p className="mt-0.5 text-xs text-emerald-900/80">
                      {formatLocalDateTime(m.scheduled_for, 'es-AR')}
                      {m.calendar_confirmed ? ' · en Calendar' : ' · pendiente Calendar'}
                    </p>
                    {m.google_calendar_html_link ? (
                      <a
                        href={m.google_calendar_html_link}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1 inline-block text-xs font-medium text-emerald-800 underline-offset-2 hover:underline"
                      >
                        Abrir en Calendar
                      </a>
                    ) : null}
                  </li>
                ))}
              </ul>
            </Section>
          ) : null}

          {hasSummaryBits || workspace?.conversation_summary ? (
            <Section title="Resumen">
              {loading && !workspace ? (
                <p className="text-sm text-nx-muted">Armando el resumen…</p>
              ) : (
                <div className="space-y-3">
                  <div className="flex flex-wrap gap-1.5">
                    {messageCounts.outbound ? (
                      <span className="inline-flex rounded-full bg-violet-50 px-2 py-0.5 text-[11px] font-medium text-violet-900 ring-1 ring-violet-100">
                        {messageCounts.outbound} envío{messageCounts.outbound === 1 ? '' : 's'}
                      </span>
                    ) : null}
                    {messageCounts.inbound ? (
                      <span className="inline-flex rounded-full bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-900 ring-1 ring-sky-100">
                        {messageCounts.inbound} respuesta{messageCounts.inbound === 1 ? '' : 's'}
                      </span>
                    ) : null}
                    {interestText ? (
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ${interestTone(interestRaw || interestText)}`}
                      >
                        Interés {interestText}
                      </span>
                    ) : null}
                  </div>
                  {lastInQuote ? (
                    <blockquote className="rounded-xl bg-sky-50/80 px-3 py-2.5 ring-1 ring-sky-100">
                      <p className="text-[10px] font-semibold uppercase tracking-wide text-sky-800/80">
                        Último que dijo
                        {exchange.lastIn?.channel ? ` · ${channelLabel(exchange.lastIn.channel)}` : ''}
                      </p>
                      <p className="mt-1 text-sm leading-relaxed text-nx-ink">«{lastInQuote}»</p>
                    </blockquote>
                  ) : null}
                  {promise ? (
                    <p className="text-sm leading-relaxed text-nx-ink">
                      <span className="text-[10px] font-semibold uppercase tracking-wide text-nx-muted">
                        Promesa
                      </span>
                      <span className="mt-0.5 block">{promise}</span>
                    </p>
                  ) : null}
                  {nextStep ? (
                    <p className="text-sm leading-relaxed text-nx-ink">
                      <span className="text-[10px] font-semibold uppercase tracking-wide text-nx-muted">
                        Próximo paso
                      </span>
                      <span className="mt-0.5 block">{nextStep}</span>
                    </p>
                  ) : null}
                </div>
              )}
            </Section>
          ) : null}

          <Section title="Canales">
            {channels.hasAny ? (
              <div className="flex flex-col gap-2">
                {channels.mail ? (
                  <p className="text-sm text-nx-ink">
                    <span className="mr-2 inline-flex rounded-md bg-nx-bg px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-nx-muted">
                      Mail
                    </span>
                    sí
                  </p>
                ) : null}
                {channels.linkedin ? (
                  <p className="text-sm text-nx-ink">
                    <span className="mr-2 inline-flex rounded-md bg-nx-bg px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-nx-muted">
                      LinkedIn
                    </span>
                    sí
                  </p>
                ) : null}
                {channels.number ? (
                  <p className="text-sm text-nx-ink">
                    <span className="mr-2 inline-flex rounded-md bg-nx-bg px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-nx-muted">
                      Número
                    </span>
                    sí
                  </p>
                ) : null}
              </div>
            ) : (
              <p className="text-sm text-nx-muted">Todavía no hay canales guardados.</p>
            )}
          </Section>

          <Section title="Último toque">
            {touch ? (
              <p className="text-sm leading-relaxed text-nx-ink">
                <span className="font-medium">
                  {touch.direction === 'inbound'
                    ? 'Respondió'
                    : touch.direction === 'outbound'
                      ? 'Le escribiste'
                      : 'Última actividad'}
                </span>
                {touch.channel ? ` por ${channelLabel(touch.channel)}` : ''}
                {touch.at ? (
                  <span className="text-nx-muted"> · {formatLocalDateTime(touch.at, 'es-AR')}</span>
                ) : null}
              </p>
            ) : (
              <p className="text-sm text-nx-muted">Todavía no hay toques con esta persona.</p>
            )}
          </Section>
        </div>
      </aside>
    </div>
  )

  return createPortal(panel, document.body)
}
