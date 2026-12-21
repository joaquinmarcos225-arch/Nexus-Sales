import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useDashboardAnalytics } from '../../context/DashboardAnalyticsContext.jsx'
import { AlertBanner } from '../../components/AlertBanner.jsx'
import { PageSection } from '../../components/ui/PageSection.jsx'
import { SortFilterTable } from '../../components/dashboard/SortFilterTable.jsx'
import { PiePercentLabel } from '../../components/charts/ChartLabels.jsx'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  NX_CHART_GRID,
  NX_CHART_LEGEND,
  NX_CHART_SERIES,
  NX_CHART_TOOLTIP,
  NX_CHART_VOLUME,
  NX_CHART,
  averageBy,
  chartAvgCaption,
  enrichSlicesWithPct,
  formatPctRate,
  pieTooltipWithPct,
} from '../../utils/chartTheme.js'
import { ChannelFunnelTable } from '../../components/dashboard/ChannelFunnelTable.jsx'
import { channelChartFill } from '../../components/dashboard/funnelInsightUi.jsx'

const RESPONSE_RATE_PAGE_SIZE = 5
const RESPONSE_RATE_ROW_PX = 30

export default function DashboardSectionOutreach() {
  const { data, loading, error, refresh } = useDashboardAnalytics()
  const [responseRatePage, setResponseRatePage] = useState(0)
  const rows = (data?.campaigns ?? []).map((c) => ({
    ...c,
    id: c.campaign_id,
    response_rate_msg: c.messages_sent > 0 ? c.prospects_responded / c.messages_sent : 0,
  }))
  const t = data?.totals
  const intel = data?.intelligence

  const chartData = rows.map((c) => ({
    name: c.name.length > 16 ? `${c.name.slice(0, 15)}…` : c.name,
    mensajes: c.messages_sent,
  }))

  const channelData = enrichSlicesWithPct(
    (data?.outreach_messages_by_channel ?? []).map((row) => ({
      name: String(row.channel || '—'),
      value: Number(row.count) || 0,
    })),
  )

  const avgMensajes = averageBy(chartData, 'mensajes')

  const campaignResponseRates = [...rows]
    .map((c) => {
      const rate = c.messages_sent > 0 ? c.prospects_responded / c.messages_sent : 0
      return {
        name: c.name.length > 24 ? `${c.name.slice(0, 23)}…` : c.name,
        campaignName: c.name,
        tasaPct: Number((rate * 100).toFixed(1)),
        mensajes: c.messages_sent,
        respuestas: c.prospects_responded,
      }
    })
    .sort((a, b) => b.tasaPct - a.tasaPct)

  const hasResponseRateData = campaignResponseRates.some((r) => r.mensajes > 0)
  const responseRatePageCount = Math.max(
    1,
    Math.ceil(campaignResponseRates.length / RESPONSE_RATE_PAGE_SIZE),
  )

  useEffect(() => {
    setResponseRatePage((page) => Math.min(page, Math.max(0, responseRatePageCount - 1)))
  }, [responseRatePageCount])

  const campaignResponseRatesPage = useMemo(() => {
    const start = responseRatePage * RESPONSE_RATE_PAGE_SIZE
    return campaignResponseRates.slice(start, start + RESPONSE_RATE_PAGE_SIZE)
  }, [campaignResponseRates, responseRatePage])

  const responseRateChartHeight = Math.max(
    108,
    campaignResponseRatesPage.length * RESPONSE_RATE_ROW_PX + 36,
  )

  return (
    <>
      <AlertBanner message={error} onDismiss={() => void refresh()} />

      {loading ? (
        <p className="text-sm text-nx-muted">Cargando…</p>
      ) : (
        <>
          {t ? (
            <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Mensajes enviados</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">{t.messages_sent}</p>
              </div>
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Contactados</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">{t.prospects_contacted}</p>
              </div>
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Respondieron</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">{t.prospects_responded}</p>
              </div>
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Tasa respuesta</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">{formatPctRate(t.response_rate)}</p>
              </div>
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Interesados</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">{t.prospects_interested}</p>
              </div>
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Sin respuesta (prospectos)</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">{data?.prospects_no_reply ?? 0}</p>
                <p className="mt-0.5 text-[10px] text-nx-muted">Contactados menos los que respondieron</p>
              </div>
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Follow-ups enviados</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">{data?.followups_sent_total ?? 0}</p>
              </div>
              <div className="rounded-xl border border-nx-border bg-nx-card p-3">
                <p className="text-[11px] font-semibold uppercase text-nx-muted">Follow-ups programados</p>
                <p className="mt-1 text-xl font-semibold text-nx-ink">
                  {intel?.pending_scheduled_followups ?? data?.pending_followups ?? 0}
                </p>
              </div>
            </div>
          ) : null}

          <div className="nx-card mb-4 p-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-nx-muted">
              Conversión por canal
            </p>
            <ChannelFunnelTable rows={data?.channel_funnel ?? []} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="h-72 w-full rounded-xl border border-nx-border bg-nx-card p-4">
              <p className="mb-0.5 text-xs font-semibold text-nx-muted">Mensajes por campaña</p>
              <p className="mb-2 text-[10px] text-nx-muted">{chartAvgCaption('Prom. mensajes', avgMensajes)}</p>
              <ResponsiveContainer width="100%" height="90%">
                <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 48 }}>
                  <CartesianGrid {...NX_CHART_GRID} />
                  <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-20} textAnchor="end" height={56} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="mensajes" fill={NX_CHART.brandHover} name="Mensajes" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="h-72 w-full rounded-xl border border-nx-border bg-nx-card p-4">
              <p className="mb-2 text-xs font-semibold text-nx-muted">Mensajes por canal</p>
              <ResponsiveContainer width="100%" height="90%">
                <PieChart>
                  <Pie
                    data={channelData.length ? channelData : [{ name: 'Sin datos', value: 1, pctLabel: '100%' }]}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={44}
                    outerRadius={72}
                    paddingAngle={2}
                    label={channelData.length ? PiePercentLabel : false}
                    labelLine={false}
                  >
                    {(channelData.length ? channelData : [{ name: 'Sin datos', value: 1 }]).map((entry, i) => (
                      <Cell
                        key={String(i)}
                        fill={
                          channelData.length
                            ? channelChartFill(entry.name)
                            : NX_CHART_SERIES[i % NX_CHART_SERIES.length]
                        }
                      />
                    ))}
                  </Pie>
                  <Tooltip {...NX_CHART_TOOLTIP} formatter={pieTooltipWithPct} />
                  <Legend {...NX_CHART_LEGEND} formatter={(value, entry) => entry?.payload?.legendLabel || value} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="mt-4 w-full rounded-xl border border-nx-border bg-nx-card p-4">
            <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
              <div>
                <p className="text-xs font-semibold text-nx-muted">Tasa de respuesta por campaña</p>
                <p className="mt-0.5 text-[10px] text-nx-muted">
                  % de mensajes enviados con respuesta, de mayor a menor
                  {responseRatePageCount > 1
                    ? ` · ${RESPONSE_RATE_PAGE_SIZE} por página`
                    : null}
                  .
                </p>
              </div>
              {hasResponseRateData && responseRatePageCount > 1 ? (
                <div className="flex items-center gap-1.5 text-[11px] text-nx-muted">
                  <button
                    type="button"
                    className="rounded-md border border-nx-border bg-white px-2 py-1 font-medium text-nx-ink hover:bg-nx-card-muted disabled:cursor-not-allowed disabled:opacity-40"
                    disabled={responseRatePage <= 0}
                    onClick={() => setResponseRatePage((p) => Math.max(0, p - 1))}
                  >
                    Anterior
                  </button>
                  <span className="min-w-[4.5rem] text-center tabular-nums">
                    {responseRatePage + 1} / {responseRatePageCount}
                  </span>
                  <button
                    type="button"
                    className="rounded-md border border-nx-border bg-white px-2 py-1 font-medium text-nx-ink hover:bg-nx-card-muted disabled:cursor-not-allowed disabled:opacity-40"
                    disabled={responseRatePage >= responseRatePageCount - 1}
                    onClick={() =>
                      setResponseRatePage((p) => Math.min(responseRatePageCount - 1, p + 1))
                    }
                  >
                    Siguiente
                  </button>
                </div>
              ) : null}
            </div>
            {!hasResponseRateData ? (
              <p className="py-6 text-center text-sm text-nx-muted">
                Todavía no hay mensajes enviados para comparar campañas.
              </p>
            ) : (
              <div style={{ height: responseRateChartHeight }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    layout="vertical"
                    data={campaignResponseRatesPage}
                    margin={{ top: 22, right: 12, left: 0, bottom: 4 }}
                    barCategoryGap="28%"
                  >
                    <CartesianGrid {...NX_CHART_GRID} horizontal={false} />
                    <XAxis
                      type="number"
                      orientation="top"
                      domain={[0, 'auto']}
                      tick={{ fontSize: 10 }}
                      tickFormatter={(v) => `${v}%`}
                      height={26}
                    />
                    <YAxis
                      type="category"
                      dataKey="name"
                      width={118}
                      tick={{ fontSize: 10, fill: NX_CHART.muted }}
                    />
                    <Tooltip
                      cursor={{ fill: 'rgba(15, 23, 42, 0.04)' }}
                      content={({ active, payload }) => {
                        if (!active || !payload?.length) return null
                        const p = payload[0].payload
                        return (
                          <div className="rounded-lg border border-nx-border bg-white px-3 py-2 text-xs shadow-md">
                            <p className="font-semibold text-nx-ink">{p.campaignName}</p>
                            <p className="mt-1 text-nx-muted">
                              {p.tasaPct}% respuesta · {p.respuestas} de {p.mensajes} mensajes
                            </p>
                          </div>
                        )
                      }}
                    />
                    <Bar
                      dataKey="tasaPct"
                      fill={NX_CHART_VOLUME.tasaRespuesta}
                      name="Tasa respuesta"
                      barSize={8}
                      radius={[0, 3, 3, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <PageSection
            className="mt-4"
            title="Detalle por campaña"
            description={`${rows.length} campaña${rows.length === 1 ? '' : 's'} · ordenable y con scroll en el panel`}
            defaultOpen={false}
          >
            <SortFilterTable
              compact
              bodyMaxHeight="min(17rem, 42vh)"
              filterPlaceholder="Filtrar campaña o SDR…"
              columns={[
                {
                  key: 'name',
                  label: 'Campaña',
                  render: (r) => (
                    <Link className="font-medium text-nx-brand hover:underline" to={`/campanas/${r.campaign_id}`}>
                      {r.name}
                    </Link>
                  ),
                },
                { key: 'seller_name', label: 'SDR/AE' },
                {
                  key: 'messages_sent',
                  label: 'Mensajes enviados',
                  sortValue: (r) => r.messages_sent,
                },
                {
                  key: 'prospects_contacted',
                  label: 'Contactados',
                  sortValue: (r) => r.prospects_contacted,
                },
                {
                  key: 'prospects_responded',
                  label: 'Respondieron',
                  sortValue: (r) => r.prospects_responded,
                },
                {
                  key: 'prospects_interested',
                  label: 'Interesados',
                  sortValue: (r) => r.prospects_interested,
                },
                {
                  key: 'prospects_not_interested',
                  label: 'No interesados',
                  sortValue: (r) => r.prospects_not_interested ?? 0,
                },
                {
                  key: 'response_rate_msg',
                  label: 'Tasa respuesta (msg)',
                  sortValue: (r) => r.response_rate_msg,
                  render: (r) => formatPctRate(r.response_rate_msg),
                },
              ]}
              rows={rows}
            />
          </PageSection>
        </>
      )}
    </>
  )
}
