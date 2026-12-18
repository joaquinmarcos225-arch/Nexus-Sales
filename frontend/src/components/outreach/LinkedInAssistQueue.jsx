import { useEffect, useMemo, useState } from 'react'
import {
  linkedInAssistStatusClass,
  linkedInAssistStatusLabel,
  linkedInUrlLabel,
} from '../../utils/linkedinAssist.js'
import { wasLiContactarDone } from '../../utils/linkedinLiSafe.js'
import { sequenceGroupLabel } from '../../utils/sequenceUi.js'
import { QueueDayHeader } from './QueueDayHeader.jsx'

function taskKey(task) {
  return Number(task?.prospect_id)
}

function taskMatchesQuery(task, q) {
  if (!q) return true
  const hay = [task.prospect_name, task.company_name, task.linkedin_url, task.message]
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
  return hay.includes(q)
}

/** Tilde gris (pendiente / clickeable) o verde (hecho). */
function StepCheck({ done, clickable = false, disabled = false, title, onClick }) {
  if (done) {
    return (
      <span
        className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-500 text-[12px] font-bold text-white shadow-sm"
        title={title || 'Hecho'}
        aria-label={title || 'Hecho'}
      >
        ✓
      </span>
    )
  }
  if (clickable) {
    return (
      <button
        type="button"
        disabled={disabled}
        title={title || 'Confirmar'}
        aria-label={title || 'Confirmar'}
        className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-zinc-300 bg-zinc-100 text-[11px] font-semibold text-zinc-400 hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-600 disabled:cursor-not-allowed disabled:opacity-40"
        onClick={onClick}
      >
        ✓
      </button>
    )
  }
  return (
    <span
      className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-zinc-300 bg-zinc-100 text-[11px] font-semibold text-zinc-400"
      title={title || 'Pendiente'}
      aria-label={title || 'Pendiente'}
    >
      ✓
    </span>
  )
}

/**
 * LI-SAFE: Contactar + tilde auto; Enviar mensaje + tilde manual (= confirmar enviado).
 * Buscador + scroll para colas grandes (~200).
 */
export function LinkedInAssistQueue({
  tasks = [],
  days = [],
  freeze = false,
  busyProspectId = null,
  onContactar,
  onEnviarMensaje,
  onMarkSent,
  invitesRemaining = null,
  invitesLimit = null,
  dmsRemaining = null,
  dmsLimit = null,
  hiddenByCap = 0,
  contactarTick = 0,
  showDailyCaps = false,
}) {
  const [expandedId, setExpandedId] = useState(null)
  const [query, setQuery] = useState('')

  const dayBuckets = useMemo(() => {
    if (Array.isArray(days) && days.length > 0) return days
    if (!tasks.length) return []
    return [
      {
        day_offset: 0,
        label: 'Hoy',
        actionable: true,
        invites_limit: invitesLimit ?? 0,
        invites_scheduled: tasks.filter((t) => t.action === 'connect').length,
        dms_limit: dmsLimit ?? 0,
        dms_scheduled: tasks.filter((t) => t.action !== 'connect').length,
        tasks,
      },
    ]
  }, [days, tasks, invitesLimit, dmsLimit])

  const allTasks = useMemo(
    () => dayBuckets.flatMap((d) => d.tasks || []),
    [dayBuckets],
  )

  const replyTasksAll = useMemo(
    () => allTasks.filter((t) => Boolean(t.is_reply) || t.action === 'reply'),
    [allTasks],
  )

  useEffect(() => {
    if (expandedId == null) return
    const stillThere = allTasks.some((t) => taskKey(t) === Number(expandedId))
    if (!stillThere) setExpandedId(null)
  }, [allTasks, expandedId])

  const q = query.trim().toLowerCase()
  const totalRaw = allTasks.length
  if (!totalRaw && !hiddenByCap) {
    return null
  }

  const showCaps = showDailyCaps && invitesLimit != null && dmsLimit != null

  function openOnly(prospectId) {
    const id = Number(prospectId)
    setExpandedId((cur) => (Number(cur) === id ? null : id))
  }

  function isReplyTask(task) {
    return Boolean(task?.is_reply) || task?.action === 'reply'
  }

  function TaskCard({ task, readOnly = false }) {
    const id = taskKey(task)
    const status = task.assist_status || 'suggested'
    const busy = Number(busyProspectId) === id
    const expanded = Number(expandedId) === id
    void contactarTick
    const contactarDone = wasLiContactarDone(id)
    const hasMessage = Boolean((task.message || '').trim())
    const locked = readOnly || freeze
    const reply = isReplyTask(task)

    return (
      <article
        className={[
          'flex min-w-0 flex-col overflow-hidden rounded-lg border border-[#0A66C2]/30 bg-white p-2 shadow-sm ring-1 ring-[#0A66C2]/10 transition-shadow',
          expanded ? 'shadow-md ring-2 ring-[#0A66C2]/35' : 'hover:shadow-md',
          readOnly ? 'opacity-75' : '',
        ].join(' ')}
      >
        {readOnly ? (
          <p className="mb-1 text-[10px] font-medium text-zinc-500">Programado · aún no disponible hoy</p>
        ) : null}

        <button
          type="button"
          className="flex w-full flex-col gap-0.5 text-left"
          onClick={() => openOnly(id)}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate text-[13px] font-semibold text-nx-ink">{task.prospect_name}</p>
              {task.company_name ? (
                <p className="truncate text-[10px] text-nx-muted">{task.company_name}</p>
              ) : null}
            </div>
            <span
              className={[
                'shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-semibold',
                linkedInAssistStatusClass(status),
              ].join(' ')}
            >
              {reply ? 'Responder' : linkedInAssistStatusLabel(status)}
            </span>
          </div>
          {task.linkedin_url ? (
            <p className="truncate text-[10px] text-[#0A66C2]/80">{linkedInUrlLabel(task.linkedin_url)}</p>
          ) : null}
          {task.message ? (
            <p
              className={[
                'mt-0.5 max-w-full text-[11px] leading-snug text-nx-muted',
                'break-words [overflow-wrap:anywhere]',
                expanded ? 'whitespace-pre-wrap' : 'line-clamp-2',
              ].join(' ')}
            >
              {task.message}
            </p>
          ) : task.action === 'connect' ? (
            <p className="mt-0.5 text-[11px] text-nx-muted">
              Primero enviá la solicitud de conexión con Contactar.
            </p>
          ) : (
            <p className="mt-0.5 text-[11px] text-nx-muted">
              {reply ? 'Generando respuesta…' : 'Generando mensaje…'}
            </p>
          )}
        </button>

        <div className="mt-auto flex flex-col gap-1.5 pt-1.5">
          {!reply ? (
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={locked || busy}
                className={[
                  'min-h-8 flex-1 rounded-lg border px-2.5 text-left text-[11px] font-semibold disabled:opacity-50',
                  contactarDone
                    ? 'border-zinc-200 bg-zinc-50 text-zinc-400 line-through decoration-zinc-400'
                    : 'border-[#0A66C2]/45 bg-white text-[#0A66C2] hover:bg-[#0A66C2]/5',
                ].join(' ')}
                onClick={() => onContactar?.(task)}
              >
                Contactar
              </button>
              <StepCheck
                done={contactarDone}
                title={contactarDone ? 'Perfil abierto' : 'Pendiente: abrir perfil'}
              />
            </div>
          ) : null}

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={locked || busy || !hasMessage}
              className="min-h-8 flex-1 rounded-lg border border-[#0A66C2]/35 bg-[#0A66C2] px-2.5 text-left text-[11px] font-semibold text-white hover:bg-[#004182] disabled:opacity-50"
              onClick={() => onEnviarMensaje?.(task)}
            >
              {busy ? '…' : reply ? 'Responder' : 'Enviar mensaje'}
            </button>
            <StepCheck
              done={false}
              clickable
              disabled={locked || busy || !hasMessage}
              title={
                reply
                  ? 'Marcar respuesta enviada (vuelve a Respondieron si contestan de nuevo)'
                  : 'Marcar como enviado (sale de la cola)'
              }
              onClick={() => onMarkSent?.(task)}
            />
          </div>
        </div>

        {task.sequence_group ? (
          <p className="mt-1 text-[10px] text-nx-muted">{sequenceGroupLabel(task.sequence_group)}</p>
        ) : null}
      </article>
    )
  }

  function SectionDivider({ title, count, subtitle }) {
    return (
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-nx-ink">
            {title}{' '}
            <span className="tabular-nums text-nx-muted">({count})</span>
          </h3>
          {subtitle ? <p className="text-[11px] text-nx-muted">{subtitle}</p> : null}
        </div>
      </div>
    )
  }

  return (
    <div className="w-full space-y-4">
      {showCaps ? (
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-nx-muted">
          <span className="rounded-full bg-[#0A66C2]/10 px-2.5 py-1 font-medium text-[#0A66C2] ring-1 ring-[#0A66C2]/20">
            Conexiones hoy:{' '}
            <span className="font-semibold text-nx-ink">
              {Math.max(0, invitesLimit - invitesRemaining)}/{invitesLimit}
            </span>
          </span>
          <span className="rounded-full bg-nx-card-muted px-2.5 py-1 font-medium ring-1 ring-nx-border">
            Mensajes hoy:{' '}
            <span className="font-semibold text-nx-ink">
              {Math.max(0, dmsLimit - dmsRemaining)}/{dmsLimit}
            </span>
          </span>
          {hiddenByCap > 0 ? (
            <span className="rounded-full bg-zinc-50 px-2.5 py-1 font-semibold text-zinc-900 ring-1 ring-zinc-200">
              {hiddenByCap} prospecto{hiddenByCap === 1 ? '' : 's'} para días siguientes
            </span>
          ) : null}
        </div>
      ) : null}

      <p className="text-[11px] text-nx-muted">
        Contactar abre el perfil. Enviar / Responder copia y abre LinkedIn; la tilde gris confirma el
        envío. Si te contestan, pegá el mensaje en Respondieron (no es Handoff).
      </p>

      {totalRaw > 0 || q ? (
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Buscar en LinkedIn (nombre, empresa)…"
          className="w-full max-w-lg rounded-lg border border-nx-border bg-white px-2.5 py-1.5 text-[12px] text-nx-ink placeholder:text-nx-muted/70 focus:border-[#0A66C2]/45 focus:outline-none focus:ring-2 focus:ring-[#0A66C2]/15"
          aria-label="Buscar en cola LinkedIn"
        />
      ) : null}

      {(() => {
        const replyFiltered = replyTasksAll.filter((t) => taskMatchesQuery(t, q))
        if (!replyFiltered.length) return null
        return (
          <section className="space-y-2">
            <SectionDivider
              title="Responder"
              count={replyFiltered.length}
              subtitle="Contestaron · copiá la respuesta y confirmá con la tilde"
            />
            <div className="max-h-[min(28rem,50vh)] overflow-y-auto overscroll-contain pr-0.5">
              <div className="grid min-w-0 grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                {replyFiltered.map((task) => (
                  <TaskCard key={`r-${taskKey(task)}`} task={task} readOnly={false} />
                ))}
              </div>
            </div>
          </section>
        )
      })()}

      {dayBuckets.map((day) => {
        const dayTasks = (day.tasks || []).filter((t) => taskMatchesQuery(t, q))
        const messageTasks = dayTasks.filter(
          (t) =>
            !isReplyTask(t) &&
            (t.action === 'message' || t.action === 'connect' || t.action === 'verify_connect'),
        )
        if (!messageTasks.length) return null
        const readOnly = day.actionable === false || Number(day.day_offset) > 0
        return (
          <div key={`li-day-${day.day_offset}`} className="space-y-3">
            <QueueDayHeader
              label={day.label || (day.day_offset === 0 ? 'Hoy' : `Día +${day.day_offset}`)}
              actionable={!readOnly}
            />
            <section>
              <SectionDivider
                title="LinkedIn"
                count={messageTasks.length}
                subtitle={
                  readOnly
                    ? 'Visible para planificar · acciones habilitadas ese día'
                    : 'Contactar · Enviar · confirmar con la tilde'
                }
              />
              <div className="mt-2 max-h-[min(28rem,50vh)] overflow-y-auto overscroll-contain pr-0.5">
                <div className="grid min-w-0 grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                  {messageTasks.map((task) => (
                    <TaskCard
                      key={`m-${day.day_offset}-${taskKey(task)}`}
                      task={task}
                      readOnly={readOnly}
                    />
                  ))}
                </div>
              </div>
            </section>
          </div>
        )
      })}

      {q && !allTasks.some((t) => taskMatchesQuery(t, q)) ? (
        <p className="rounded-lg border border-dashed border-[#0A66C2]/25 bg-white/80 px-3 py-3 text-center text-[12px] text-nx-muted">
          Sin coincidencias para “{query.trim()}”.
        </p>
      ) : null}
    </div>
  )
}
