import { Link } from 'react-router-dom'
import { useMemo, useState } from 'react'
import { useCompany } from '../../context/CompanyContext.jsx'
import { AlertBanner } from '../../components/AlertBanner.jsx'
import { PageHeader } from '../../layout/PageHeader'
import { useDashboardAnalytics } from '../../context/DashboardAnalyticsContext.jsx'
import { useFlattenedProspects } from '../../hooks/useFlattenedProspects.js'
import { useAuth } from '../../context/AuthContext.jsx'
import { isManagerOrGerente } from '../../data/navigation.js'
import { countByPipelineStage } from '../../utils/pipelineStages.js'
import { WorkspaceGoLiveChecklist } from '../../components/dashboard/WorkspaceGoLiveChecklist.jsx'
import { SdrConsolePillars } from '../../components/dashboard/SdrConsolePillars.jsx'
import { ConsoleActionPanel } from '../../components/dashboard/ConsoleActionPanel.jsx'
import { StatCard } from '../../components/ui/Card.jsx'
import { PageSection } from '../../components/ui/PageSection.jsx'
import { ChannelFunnelTable } from '../../components/dashboard/ChannelFunnelTable.jsx'
import { userDisplayFirstName } from '../../utils/userDisplayName.js'
import { useLinkedInPending } from '../../hooks/useLinkedInPending.js'
import { useWhatsAppPending } from '../../hooks/useWhatsAppPending.js'
import { useMeetingsPending } from '../../hooks/useMeetingsPending.js'
import { formatLocalDateTime } from '../../utils/instantFormat.js'
import { downloadAnalyticsCsv } from '../../utils/api.js'

function pct(x) {
  if (x == null || Number.isNaN(x)) {
    return '0%'
  }
  return `${(Number(x) * 100).toFixed(1)}%`
}

function fmtDate(iso) {
  return formatLocalDateTime(iso, 'es-AR')
}

export default function DashboardOverview() {
  const { company, companyId } = useCompany()
  const { user } = useAuth()
  const { data, loading, error, refresh } = useDashboardAnalytics()
  const { rows: pulseRows, loading: loadingPulse } = useFlattenedProspects(companyId)
  const { count: linkedInPending, href: linkedInHref } = useLinkedInPending(companyId)
  const { count: whatsAppPending } = useWhatsAppPending(companyId)
  const { count: meetingsPending, href: meetingsHref } = useMeetingsPending(companyId)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState(null)
  const t = data?.totals
  const intel = data?.intelligence
  const commercial = data?.commercial
  const firstName = userDisplayFirstName(user)
  const showManagerPipeline = isManagerOrGerente(user)
  const pipelineCounts = useMemo(() => countByPipelineStage(pulseRows), [pulseRows])

  async function handleExportCsv() {
    if (!companyId) return
    setExporting(true)
    setExportError(null)
    try {
      await downloadAnalyticsCsv(companyId)
    } catch (e) {
      setExportError(e instanceof Error ? e.message : String(e))
    } finally {
      setExporting(false)
    }
  }

  return (
    <>
      <PageHeader
        icon={null}
        title={firstName ? `Hola, ${firstName}. Esto es lo que pasa hoy` : 'Resumen del día'}
        actions={
          companyId ? (
            <button
              type="button"
              disabled={exporting}
              className="rounded-lg border border-nx-border bg-white px-3 py-1.5 text-xs font-semibold text-nx-ink hover:bg-nx-card-muted disabled:opacity-60"
              onClick={() => void handleExportCsv()}
            >
              {exporting ? 'Exportando…' : 'Exportar CSV'}
            </button>
          ) : null
        }
      />
      <AlertBanner message={error} onDismiss={() => void refresh()} />
      <AlertBanner message={exportError} onDismiss={() => setExportError(null)} />

      {companyId ? (
        <div className="mt-6 space-y-6">
          <WorkspaceGoLiveChecklist />
          <SdrConsolePillars />

          <PageSection
            title="Tu día"
            description="Indicadores accionables para la jornada."
            collapsible={false}
          >
            <div className="grid gap-4 lg:grid-cols-3">
              <div className="lg:col-span-2">
                <div className="grid gap-3 sm:grid-cols-2">
                  <StatCard
                    label="LinkedIn por enviar"
                    value={String(linkedInPending)}
                    hint="Cola LinkedIn asistida (todas las campañas)."
                  />
                  <StatCard
                    label="WhatsApp por enviar"
                    value={String(whatsAppPending)}
                    hint="WhatsApp automático (Meow). Sin cola manual."
                  />
                  <StatCard
                    label="Reuniones programadas"
                    value={String(
                      (commercial?.meetings_pending ?? 0) + (commercial?.meetings_confirmed ?? 0),
                    )}
                    hint="Reuniones pendientes o confirmadas en agenda."
                  />
                  <StatCard
                    label="Follow-ups pendientes"
                    value={String(data?.pending_followups ?? intel?.pending_scheduled_followups ?? 0)}
                    hint="Seguimientos programados."
                  />
                  <StatCard
                    label="Preparación en cola"
                    value={String(intel?.pending_tasks_total ?? 0)}
                    hint="Tareas operativas pendientes (seguimiento, respuestas, auto-reply, enfriados)."
                  />
                </div>
                {loadingPulse ? (
                  <p className="mt-3 text-xs text-nx-muted">Actualizando prospectos en vivo…</p>
                ) : null}
              </div>

              <ConsoleActionPanel
                todos={[
                  {
                    id: 'linkedin',
                    label: 'LinkedIn por enviar',
                    count: linkedInPending,
                    to: linkedInHref,
                    tone: 'linkedin',
                    priority: 1,
                  },
                  {
                    id: 'meetings',
                    label: 'Reuniones agendadas',
                    count: meetingsPending,
                    to: meetingsHref,
                    tone: 'meeting',
                    priority: 2,
                  },
                ]}
              />
            </div>
          </PageSection>

          {showManagerPipeline ? (
            <PageSection
              title="Base del equipo"
              description="Prospectos guardados en la base interna — vista manager."
              collapsible={false}
            >
              <div className="flex flex-wrap items-center gap-3">
                <Link
                  to="/explorar/pipeline"
                  className="rounded-lg bg-nx-ink px-4 py-2 text-xs font-semibold text-white hover:opacity-90"
                >
                  Ver base completa
                </Link>
                <span className="text-xs text-nx-muted">
                  Interesados:{' '}
                  <strong className="text-nx-ink">{pipelineCounts.interesado || 0}</strong>
                  {' · '}
                  Reuniones:{' '}
                  <strong className="text-nx-ink">
                    {(pipelineCounts.reunion_agendada || 0) + (pipelineCounts.reunion_pendiente || 0)}
                  </strong>
                  {' · '}
                  Respondieron:{' '}
                  <strong className="text-nx-ink">{pipelineCounts.respondio || 0}</strong>
                </span>
              </div>
            </PageSection>
          ) : null}
        </div>
      ) : null}

      {loading ? (
        <div className="rounded-lg border border-nx-border bg-nx-card px-4 py-6 text-center text-sm text-nx-muted">
          Cargando analítica…
        </div>
      ) : null}

      {t ? (
        <div className="mt-6 space-y-4">
          <PageSection
            title="Métricas generales"
            description="Campañas, prospectos y tasas de la empresa."
            defaultOpen={false}
          >
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              <StatCard label="Campañas activas" value={String(t.campaigns_active)} hint="En curso o listas." />
              <StatCard label="Campañas pausadas" value={String(t.campaigns_paused)} />
              <StatCard
                label="Otras campañas"
                value={String(t.campaigns_other)}
                hint="Borrador, completadas u otros estados."
              />
              <StatCard label="Prospectos importados" value={String(t.prospects_imported)} />
              <StatCard label="Prospectos activos" value={String(t.prospects_active)} />
              <StatCard label="Contactados" value={String(t.prospects_contacted)} />
              <StatCard label="Respondieron" value={String(t.prospects_responded)} />
              <StatCard label="Interesados" value={String(t.prospects_interested)} />
              <StatCard label="Reuniones generadas" value={String(t.meetings_booked)} />
              <StatCard label="Tasa de respuesta" value={pct(t.response_rate)} />
              <StatCard label="Tasa de interés" value={pct(t.interest_rate)} />
              <StatCard label="Mensajes enviados" value={String(t.messages_sent)} />
              <StatCard label="Última actividad" value={fmtDate(t.last_activity_at)} />
            </div>
          </PageSection>

          <PageSection
            title="Qué canal convierte"
            description="Enviados, respuestas y reuniones por LinkedIn, email y WhatsApp."
            collapsible={false}
          >
            {loading && !(data?.channel_funnel || []).length ? (
              <p className="text-sm text-nx-muted">Cargando canales…</p>
            ) : (
              <ChannelFunnelTable rows={data?.channel_funnel ?? []} />
            )}
          </PageSection>

          <div className="nx-card-muted flex flex-wrap items-center gap-2 rounded-xl px-4 py-3 text-sm">
            <span className="text-nx-muted">Más detalle:</span>
            <Link to="/dashboard/outreach" className="nx-btn nx-btn-ghost text-xs">
              Outreach
            </Link>
            <Link to="/dashboard/reuniones" className="nx-btn nx-btn-ghost text-xs">
              Reuniones
            </Link>
            <Link to="/campanas" className="nx-btn nx-btn-ghost text-xs">
              Campañas
            </Link>
          </div>
        </div>
      ) : null}

      {!loading && !t && !error ? (
        <p className="text-sm text-nx-muted">Sin datos de analítica para esta empresa.</p>
      ) : null}
    </>
  )
}
