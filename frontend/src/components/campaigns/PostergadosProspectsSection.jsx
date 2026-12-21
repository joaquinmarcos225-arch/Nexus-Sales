import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { CollapsibleSection } from '../ui/CollapsibleSection.jsx'
import { fetchCampaigns } from '../../utils/api.js'
import { formatLocalDateTime } from '../../utils/instantFormat.js'

function statusLine(p) {
  const group = String(p?.sequence_group || '')
  if (group === 'postergado' && p?.defer_resume_at) {
    return `Le escribimos el ${formatLocalDateTime(p.defer_resume_at)}`
  }
  if (group === 'reuniones') return 'Reunión agendada'
  if (group === 'encajonado') return 'Cerrado'
  return 'Reactivación en curso'
}

export function PostergadosProspectsSection({ companyId, prospects, loading, onOpenProspect }) {
  const [originNames, setOriginNames] = useState({})

  useEffect(() => {
    if (!companyId) return undefined
    let cancelled = false
    ;(async () => {
      try {
        const rows = await fetchCampaigns(companyId)
        if (cancelled || !Array.isArray(rows)) return
        const map = {}
        for (const c of rows) map[c.id] = c.name
        setOriginNames(map)
      } catch {
        if (!cancelled) setOriginNames({})
      }
    })()
    return () => {
      cancelled = true
    }
  }, [companyId])

  const sorted = useMemo(() => {
    const rows = Array.isArray(prospects) ? [...prospects] : []
    const ts = (p) => {
      const t = p?.defer_resume_at ? Date.parse(p.defer_resume_at) : NaN
      return Number.isFinite(t) ? t : Number.MAX_SAFE_INTEGER
    }
    return rows.sort((a, b) => ts(a) - ts(b))
  }, [prospects])

  return (
    <CollapsibleSection
      id="campaign-postergados-prospects"
      title="Cuentas postergadas"
      subtitle="Pidieron que les escribamos más adelante. Nexus las recontacta en esa fecha por el canal donde respondieron y suma 2 toques cortos si no contestan."
      badge={loading ? '…' : sorted.length}
      defaultOpen
      scrollBody
      icon="historial"
    >
      {loading && sorted.length === 0 ? (
        <p className="text-sm text-nx-ink">Cargando…</p>
      ) : sorted.length === 0 ? (
        <p className="text-sm text-nx-ink">
          Todavía no hay cuentas postergadas. Cuando alguien responda «escribime en marzo» o similar, aparece acá.
        </p>
      ) : (
        <ul className="divide-y divide-nx-border">
          {sorted.map((p) => {
            const originId = p.origin_campaign_id
            const originName = originId ? originNames[originId] : null
            return (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div className="min-w-0">
                  <button
                    type="button"
                    className="text-left text-sm font-medium text-nx-ink underline-offset-2 hover:text-nx-brand hover:underline"
                    onClick={() => onOpenProspect?.(p)}
                  >
                    {p.name || 'Sin nombre'}
                  </button>
                  <p className="mt-0.5 text-xs text-nx-ink/80">
                    {[p.role, p.company_name].filter(Boolean).join(' · ') || '—'}
                  </p>
                  {originId ? (
                    <p className="mt-0.5 text-[11px] text-nx-muted">
                      Venía de{' '}
                      <Link
                        to={`/campanas/${originId}`}
                        className="font-medium text-nx-brand hover:text-nx-brand-hover"
                      >
                        {originName || `campaña #${originId}`}
                      </Link>
                    </p>
                  ) : null}
                </div>
                <span className="rounded-md border border-nx-border bg-nx-card px-2 py-1 text-[11px] font-medium text-nx-ink">
                  {statusLine(p)}
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </CollapsibleSection>
  )
}
