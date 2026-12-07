import { useEffect, useMemo, useState } from 'react'
import { sequenceGroupLabel } from '../../utils/sequenceUi.js'

function taskKey(task) {
  return Number(task?.prospect_id)
}

/**
 * Cola manual de llamadas — teléfono listo, sin automatización.
 */
export function CallAssistQueue({
  tasks = [],
  freeze = false,
  busyProspectId = null,
  onMarkDone,
}) {
  const [expandedId, setExpandedId] = useState(null)

  const allTasks = useMemo(() => (Array.isArray(tasks) ? tasks : []), [tasks])

  useEffect(() => {
    if (expandedId == null) return
    const stillThere = allTasks.some((t) => taskKey(t) === Number(expandedId))
    if (!stillThere) setExpandedId(null)
  }, [allTasks, expandedId])

  if (!allTasks.length) {
    return (
      <p className="rounded-lg border border-dashed border-violet-300/50 bg-violet-50/40 px-3 py-4 text-center text-[12px] text-nx-muted">
        Sin llamadas pendientes. Aparecen cuando la secuencia llega a un toque Llamada y hay teléfono.
      </p>
    )
  }

  function openOnly(prospectId) {
    const id = Number(prospectId)
    setExpandedId((cur) => (Number(cur) === id ? null : id))
  }

  return (
    <div className="space-y-2">
      <p className="text-[11px] text-nx-muted">
        Tocá a la persona y marcá el número vos. Cuando termines, marcá hecho.
      </p>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {allTasks.map((task) => {
          const id = taskKey(task)
          const busy = Number(busyProspectId) === id
          const expanded = Number(expandedId) === id
          const locked = freeze

          return (
            <article
              key={`call-${id}`}
              className={[
                'flex flex-col rounded-lg border border-violet-300/45 bg-white p-3 shadow-sm ring-1 ring-violet-200/30',
                expanded ? 'ring-2 ring-violet-400/40' : 'hover:shadow-md',
              ].join(' ')}
            >
              <button
                type="button"
                className="flex w-full flex-col gap-0.5 text-left"
                onClick={() => openOnly(id)}
              >
                <p className="truncate text-[13px] font-semibold text-violet-950">{task.prospect_name}</p>
                {task.company_name ? (
                  <p className="truncate text-[10px] text-nx-muted">{task.company_name}</p>
                ) : null}
                {task.role ? (
                  <p className="truncate text-[10px] text-violet-800/80">{task.role}</p>
                ) : null}
              </button>

              <a
                href={task.phone_tel}
                className="mt-2 block rounded-lg border border-violet-300/50 bg-violet-50/80 px-2.5 py-2 text-[13px] font-semibold tabular-nums text-violet-900 hover:bg-violet-100"
              >
                {task.phone_display}
              </a>

              {task.sequence_day ? (
                <p className="mt-1 text-[10px] text-violet-800/70">Toque día {task.sequence_day}</p>
              ) : null}

              <div className="mt-auto flex flex-wrap gap-2 pt-2">
                <a
                  href={task.phone_tel}
                  onClick={() => setExpandedId(id)}
                  className="min-h-8 flex-1 rounded-lg bg-violet-600 px-2.5 py-1.5 text-center text-[11px] font-semibold text-white hover:bg-violet-700"
                >
                  Llamar
                </a>
                <button
                  type="button"
                  disabled={locked || busy}
                  className="min-h-8 flex-1 rounded-lg border border-violet-400/50 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-violet-900 hover:bg-violet-50 disabled:opacity-40"
                  onClick={() => onMarkDone?.(task)}
                >
                  {busy ? '…' : 'Marcar hecho'}
                </button>
              </div>

              {task.sequence_group ? (
                <p className="mt-1 text-[10px] text-nx-muted">{sequenceGroupLabel(task.sequence_group)}</p>
              ) : null}
            </article>
          )
        })}
      </div>
    </div>
  )
}
