import { useCallback, useEffect, useState } from 'react'
import {
  fetchCampaignProspects,
  fetchCampaigns,
  fetchProspectBaseProspects,
} from '../utils/api.js'
import { isProspectBaseCampaign } from '../utils/prospectBaseCampaign.js'

/**
 * Prospectos de todas las campañas de la empresa (para tablas de reportes).
 */
export function useFlattenedProspects(companyId) {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [reloadToken, setReloadToken] = useState(0)

  const reload = useCallback(() => {
    setReloadToken((n) => n + 1)
  }, [])

  useEffect(() => {
    if (!companyId) {
      setRows([])
      setLoading(false)
      return
    }
    let cancelled = false
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const [campaigns, baseProspects] = await Promise.all([
          fetchCampaigns(companyId),
          fetchProspectBaseProspects(companyId).catch(() => []),
        ])
        if (cancelled) {
          return
        }
        const cList = (Array.isArray(campaigns) ? campaigns : []).filter(
          (c) => !isProspectBaseCampaign(c),
        )
        const lists = await Promise.all(
          cList.map((c) =>
            fetchCampaignProspects(c.id).catch(() => []),
          ),
        )
        if (cancelled) {
          return
        }
        const flat = []
        cList.forEach((c, i) => {
          const ownerName = (c.seller_name || '').trim() || '—'
          for (const p of lists[i] || []) {
            flat.push({
              ...p,
              campaign_id: c.id,
              campaign_name: c.name,
              product_name: c.product_name || p.product_name || '',
              campaign_status: c.status,
              seller_id: c.seller_id,
              prospect_owner_name: ownerName,
            })
          }
        })
        for (const p of baseProspects || []) {
          flat.push({
            ...p,
            campaign_id: p.campaign_id,
            campaign_name: 'Base',
            product_name: p.product_name || '',
            campaign_status: 'ready',
            seller_id: p.owner_user_id,
            prospect_owner_name: (p.owner_name || '').trim() || '—',
          })
        }
        setRows(flat)
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : String(e))
          setRows([])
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
  }, [companyId, reloadToken])

  return { rows, loading, error, reload }
}
