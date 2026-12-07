import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchCompanyOutreachTasks } from '../../utils/api.js'

function labelForKind(task) {
  const fromApi = (task?.action_label || '').trim()
  if (fromApi) {
    return fromApi
  }
  return 'Tarea'
}

export function RecommendedActionsSection({
  companyId,
  campaignId = null,
  title = 'Acciones recomendadas por Nexus',
  reloadKey = 0,
  taskKind = null,
  limit = null,
  showConversationLink = false,
}) {
  const [tasks, setTasks] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!companyId) {
      setTasks([])
      setLoading(false)
      return
    }
    let cancelled = false
    setLoading(true)
    setError(null)
    void fetchCompanyOutreachTasks(companyId, {
      status: 'pending',
      campaignId: campaignId ?? undefined,
      taskKind: taskKind ?? undefined,
      limit: limit ?? undefined,
    })
      .then((list) => {
        if (!cancelled) {
          setTasks(Array.isArray(list) ? list : [])
        }
      })
      .catch((e) => {
        if (!cancelled) {
          setTasks([])
          setError(e instanceof Error ? e.message : String(e))
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [companyId, campaignId, reloadKey, taskKind, limit])

  const grouped = useMemo(() => {
    const m = new Map()
    for (const t of tasks) {
      const k = labelForKind(t)
      if (!m.has(k)) {
        m.set(k, [])
      }
      m.get(k).push(t)
    }
    return m
  }, [tasks])

  if (!companyId) {
    return null
  }

  return (
    <div className="rounded-xl border border-nx-border bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-nx-ink">{title}</h2>
        {campaignId != null ? (
          <span className="text-[11px] text-nx-muted">Solo esta campaña</span>
        ) : (
          <span className="text-[11px] text-nx-muted">Toda la empresa</span>
        )}
      </div>
      {error ? (
        <p className="mt-2 text-xs text-red-700">{error}</p>
      ) : null}
      {loading ? (
        <p className="mt-3 text-xs text-nx-muted">Cargando tareas…</p>
      ) : tasks.length === 0 ? (
        <p className="mt-3 text-sm text-nx-muted">
          No hay tareas pendientes. Ejecutá Autopilot o outreach para generar seguimiento y alertas.
        </p>
      ) : (
        <div className="mt-3 space-y-4">
          {[...grouped.entries()].map(([kindLabel, rows]) => (
            <div key={kindLabel}>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-nx-muted">
                {kindLabel}
              </p>
              <ul className="mt-1.5 space-y-2 text-sm text-nx-ink">
                {rows.slice(0, 8).map((task) => (
                  <li
                    key={task.id}
                    className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-nx-border bg-nx-card-muted/80 px-2 py-1.5"
                  >
                    <div className="min-w-0 max-w-[42rem]">
                      <p className="font-semibold text-nx-ink">
                        {(task.headline || '').trim() || task.title}
                      </p>
                      <p className="mt-1 text-xs text-nx-muted">
                        <span className="font-medium text-nx-ink">Campaña:</span>{' '}
                        {(task.campaign_name || '').trim() || '—'}
                        {' · '}
                        <span className="font-medium text-nx-ink">Prospecto:</span>{' '}
                        {(task.prospect_name || '').trim() || '—'}
                        {(task.prospect_company || '').trim()
                          ? ` (${(task.prospect_company || '').trim()})`
                          : ''}
                      </p>
                      {(task.reason || '').trim() ? (
                        <p className="mt-1 text-xs text-nx-muted">
                          <span className="font-medium text-nx-ink">Motivo:</span> {task.reason}
                        </p>
                      ) : null}
                      {(task.suggested_action || '').trim() ? (
                        <p className="mt-1 text-xs text-nx-muted">
                          <span className="font-medium text-nx-ink">Acción sugerida:</span>{' '}
                          {task.suggested_action}
                        </p>
                      ) : null}
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-1">
                      {showConversationLink && task.prospect_id ? (
                        <Link
                          to={`/campanas/${task.campaign_id}?prospect=${task.prospect_id}&focus=outreach`}
                          className="text-xs font-semibold text-zinc-700 hover:text-zinc-900"
                        >
                          Ver conversación
                        </Link>
                      ) : null}
                      <Link
                        to={`/campanas/${task.campaign_id}${task.prospect_id ? `?prospect=${task.prospect_id}` : ''}`}
                        className="text-xs font-semibold text-zinc-700 hover:text-zinc-900"
                      >
                        Abrir campaña
                      </Link>
                    </div>
                  </li>
                ))}
              </ul>
              {rows.length > 8 ? (
                <p className="mt-1 text-[11px] text-nx-subtle">+{rows.length - 8} más…</p>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
