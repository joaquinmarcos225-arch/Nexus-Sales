import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext.jsx'
import { useCompany } from '../../context/CompanyContext.jsx'
import { sidebarNavForRole } from '../../data/navigation.js'
import { fetchCampaigns, fetchCampaignProspects } from '../../utils/api.js'

/**
 * @typedef {{ id: string, label: string, meta?: string, to: string, keywords?: string }} SearchItem
 */

function normalize(text) {
  return String(text || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
}

/**
 * @param {SearchItem[]} items
 * @param {string} query
 */
function filterItems(items, query) {
  const q = normalize(query.trim())
  if (!q) {
    return items.slice(0, 14)
  }
  return items
    .filter((item) => {
      const hay = normalize(`${item.label} ${item.meta || ''} ${item.keywords || ''}`)
      return hay.includes(q)
    })
    .slice(0, 20)
}

export function useGlobalSearchHotkey(openSearch) {
  useEffect(() => {
    function onKeyDown(event) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        openSearch()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [openSearch])
}

/**
 * @param {{ open: boolean, onClose: () => void }} props
 */
export function GlobalSearch({ open, onClose }) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const { companyId } = useCompany()
  const [query, setQuery] = useState('')
  const [baseItems, setBaseItems] = useState(/** @type {SearchItem[]} */ ([]))
  const [prospectItems, setProspectItems] = useState(/** @type {SearchItem[]} */ ([]))
  const [loading, setLoading] = useState(false)
  const [prospectsLoading, setProspectsLoading] = useState(false)
  const [activeIndex, setActiveIndex] = useState(0)
  const inputRef = useRef(null)

  const items = useMemo(() => [...baseItems, ...prospectItems], [baseItems, prospectItems])

  useEffect(() => {
    if (!open) {
      setQuery('')
      setActiveIndex(0)
      return
    }
    inputRef.current?.focus()
  }, [open])

  useEffect(() => {
    if (!open || !companyId) {
      return undefined
    }
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setProspectItems([])
      try {
        /** @type {SearchItem[]} */
        const index = []

        for (const nav of sidebarNavForRole(user)) {
          index.push({
            id: `nav-${nav.to}`,
            label: nav.label,
            meta: 'Navegación',
            to: nav.to,
            keywords: nav.label,
          })
        }

        index.push({
          id: 'dash-go-live',
          label: 'Go-live',
          meta: 'Consola',
          to: '/dashboard/go-live',
          keywords: 'go live checklist',
        })

        const campaigns = await fetchCampaigns(companyId)
        const list = Array.isArray(campaigns) ? campaigns : []

        for (const campaign of list) {
          index.push({
            id: `camp-${campaign.id}`,
            label: campaign.name,
            meta: 'Campaña',
            to: `/campanas/${campaign.id}`,
            keywords: `campaña campaign ${campaign.status || ''}`,
          })
        }

        if (!cancelled) {
          setBaseItems(index)
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    })()

    return () => {
      cancelled = true
    }
  }, [open, companyId, user])

  useEffect(() => {
    if (!open || !companyId) {
      return undefined
    }
    const q = normalize(query.trim())
    if (q.length < 2) {
      setProspectItems([])
      setProspectsLoading(false)
      return undefined
    }

    let cancelled = false
    const timer = window.setTimeout(() => {
      void (async () => {
        setProspectsLoading(true)
        try {
          const campaigns = await fetchCampaigns(companyId)
          const list = Array.isArray(campaigns) ? campaigns : []
          const narrowed = list
            .filter((c) => normalize(`${c.name || ''} ${c.status || ''}`).includes(q))
            .slice(0, 8)
          const targets = narrowed.length > 0 ? narrowed : list.slice(0, 5)

          const prospectLists = await Promise.all(
            targets.map((c) => fetchCampaignProspects(c.id).catch(() => [])),
          )

          /** @type {SearchItem[]} */
          const found = []
          searchProspects: for (let i = 0; i < targets.length; i += 1) {
            const campaign = targets[i]
            for (const prospect of prospectLists[i] || []) {
              const name = prospect.name || prospect.full_name || `Prospecto #${prospect.id}`
              const company = prospect.company_name || prospect.company || ''
              const hay = normalize(`${name} ${company} ${prospect.email || ''}`)
              if (!hay.includes(q)) continue
              found.push({
                id: `prospect-${prospect.id}`,
                label: name,
                meta: company ? `${company} · ${campaign.name}` : campaign.name,
                to: `/campanas/${campaign.id}?prospect=${prospect.id}&focus=outreach`,
                keywords: `${name} ${company} prospecto lead ${prospect.email || ''}`,
              })
              if (found.length >= 25) break searchProspects
            }
          }

          if (!cancelled) {
            setProspectItems(found.slice(0, 25))
          }
        } finally {
          if (!cancelled) {
            setProspectsLoading(false)
          }
        }
      })()
    }, 280)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [open, companyId, query])

  const results = useMemo(() => filterItems(items, query), [items, query])

  useEffect(() => {
    setActiveIndex(0)
  }, [query, open])

  const go = useCallback(
    (item) => {
      if (!item) {
        return
      }
      onClose()
      navigate(item.to)
    },
    [navigate, onClose],
  )

  const handleInputKeyDown = useCallback(
    (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
        return
      }
      if (event.key === 'ArrowDown') {
        event.preventDefault()
        setActiveIndex((i) => Math.min(i + 1, Math.max(0, results.length - 1)))
        return
      }
      if (event.key === 'ArrowUp') {
        event.preventDefault()
        setActiveIndex((i) => Math.max(i - 1, 0))
        return
      }
      if (event.key === 'Enter') {
        event.preventDefault()
        go(results[activeIndex])
      }
    },
    [onClose, results, activeIndex, go],
  )

  if (!open) {
    return null
  }

  const modal = (
    <div className="nx-search-overlay" role="presentation" onClick={onClose}>
      <div
        className="nx-search-dialog border border-nx-border bg-white text-nx-ink shadow-2xl"
        role="dialog"
        aria-modal="true"
        aria-label="Búsqueda global"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="border-b border-nx-border px-4 py-3">
          <input
            ref={inputRef}
            type="text"
            className="nx-search-input"
            placeholder="Buscar campañas y páginas…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={handleInputKeyDown}
            autoComplete="off"
            name="nx-global-search"
            spellCheck={false}
            autoCorrect="off"
            autoCapitalize="off"
            style={{ color: '#0f172a', WebkitTextFillColor: '#0f172a', caretColor: '#dc2626' }}
          />
        </div>
        <ul className="max-h-[min(24rem,50vh)] overflow-y-auto py-2" role="listbox">
          {loading && baseItems.length === 0 ? (
            <li className="px-4 py-6 text-center text-sm text-nx-muted">Indexando…</li>
          ) : null}
          {prospectsLoading ? (
            <li className="px-4 py-2 text-center text-xs text-nx-muted">Buscando prospectos…</li>
          ) : null}
          {!loading && results.length === 0 ? (
            <li className="px-4 py-6 text-center text-sm text-nx-muted">Sin resultados</li>
          ) : null}
          {results.map((item, index) => (
            <li key={item.id} role="option" aria-selected={index === activeIndex}>
              <button
                type="button"
                className={[
                  'nx-search-result flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left',
                  index === activeIndex ? 'nx-search-result--active' : '',
                ]
                  .filter(Boolean)
                  .join(' ')}
                onMouseEnter={() => setActiveIndex(index)}
                onClick={() => go(item)}
              >
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium text-nx-ink">{item.label}</span>
                  {item.meta ? (
                    <span className="block truncate text-xs text-nx-muted">{item.meta}</span>
                  ) : null}
                </span>
                <span className="shrink-0 text-[10px] uppercase tracking-wide text-nx-subtle">Ir →</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )

  return createPortal(modal, document.body)
}
