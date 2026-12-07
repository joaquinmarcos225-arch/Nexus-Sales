import { useMemo, useState } from 'react'
import { useCompany } from '../../context/CompanyContext.jsx'
import { useAuth } from '../../context/AuthContext.jsx'
import { AlertBanner } from '../../components/AlertBanner.jsx'
import { PageHeader } from '../../layout/PageHeader'
import { SortFilterTable } from '../../components/dashboard/SortFilterTable.jsx'
import { useFlattenedProspects } from '../../hooks/useFlattenedProspects.js'
import { isManagerOrGerente } from '../../data/navigation.js'
import { PIPELINE_STAGES, pipelineStageKey, pipelineStageLabel } from '../../utils/pipelineStages.js'
import { formatLocalDateTime } from '../../utils/instantFormat.js'
import { commercialStateBadgeClass } from '../../utils/commercialUi.js'
import { ProspectStoredChannels } from '../../components/prospects/ProspectStoredChannels.jsx'
import { ProspectMemoryPanel } from '../../components/prospects/ProspectMemoryPanel.jsx'
import { prospectStoredChannels } from '../../utils/prospectStoredChannels.js'

function stageBadgeClass(key) {
  const tone = PIPELINE_STAGES.find((s) => s.key === key)?.tone
  if (tone === 'green') return 'bg-emerald-100 text-emerald-900 ring-emerald-200/80'
  if (tone === 'hot') return 'bg-red-100 text-red-800 ring-red-200/80'
  if (tone === 'warm') return 'bg-amber-100 text-amber-900 ring-amber-200/80'
  if (tone === 'muted') return 'bg-nx-bg text-nx-muted ring-nx-border'
  return 'bg-sky-50 text-sky-900 ring-sky-200/70'
}

export default function DashboardPipelinePage() {
  const { user } = useAuth()
  const { companyId } = useCompany()
  const { rows, loading, error } = useFlattenedProspects(companyId)
  const [openProspect, setOpenProspect] = useState(null)

  const managerView = isManagerOrGerente(user)

  const filteredRows = useMemo(
    () =>
      rows.map((p) => ({
        ...p,
        pipeline_stage: pipelineStageKey(p),
        pipeline_stage_label: pipelineStageLabel(pipelineStageKey(p)),
      })),
    [rows],
  )

  const columns = [
    {
      key: 'name',
      label: 'Prospecto',
      render: (r) => (
        <span className="font-medium text-nx-ink">{r.name || 'Sin nombre'}</span>
      ),
    },
    {
      key: 'commercial_state_label',
      label: 'Estado',
      render: (r) => (
        <span
          className={[
            'inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset',
            commercialStateBadgeClass(r.commercial_state),
          ].join(' ')}
        >
          {r.commercial_state_label || '—'}
        </span>
      ),
    },
    {
      key: 'pipeline_stage_label',
      label: 'Etapa',
      render: (r) => (
        <span
          className={[
            'inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1',
            stageBadgeClass(r.pipeline_stage),
          ].join(' ')}
        >
          {r.pipeline_stage_label}
        </span>
      ),
    },
    { key: 'campaign_name', label: 'Campaña', className: 'max-w-[8rem] truncate' },
    {
      key: 'channels',
      label: 'Canales',
      sortValue: (r) => {
        const ch = prospectStoredChannels(r)
        return [ch.email, ch.whatsapp, ch.linkedinLabel].filter(Boolean).join(' ')
      },
      render: (r) => <ProspectStoredChannels prospect={r} />,
    },
    {
      key: 'prospect_owner_name',
      label: 'Prospecta',
      className: 'max-w-[7rem] truncate',
    },
    {
      key: 'last_inbound_at',
      label: 'Último inbound',
      render: (r) => formatLocalDateTime(r.last_inbound_at, 'es-AR') || '—',
    },
  ]

  if (!managerView) {
    return (
      <>
        <PageHeader title="Base" description="Base interna de prospectos de la empresa." />
        <p className="rounded-xl border border-dashed border-nx-border px-4 py-8 text-center text-sm text-nx-muted">
          Tu rol no tiene acceso a esta vista. Pedile a un manager o director de la empresa.
        </p>
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="Base de prospectos"
        description="Todos los prospectos de la empresa en una sola base interna. Tocá una persona para ver canales, último toque e ida y vuelta."
      />
      <AlertBanner message={error} />

      {loading ? (
        <p className="text-sm text-nx-muted">Cargando base…</p>
      ) : (
        <SortFilterTable
          columns={columns}
          rows={filteredRows}
          filterPlaceholder="Buscar prospecto, campaña o quien prospecta…"
          bodyMaxHeight="min(28rem, 55vh)"
          onRowClick={setOpenProspect}
        />
      )}
      <ProspectMemoryPanel
        prospect={openProspect}
        open={Boolean(openProspect)}
        onClose={() => setOpenProspect(null)}
      />
    </>
  )
}
