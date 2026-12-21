import { useCallback, useEffect, useMemo, useState } from 'react'
import { useCompany } from '../context/CompanyContext.jsx'
import { useAuth } from '../context/AuthContext.jsx'
import { AlertBanner } from '../components/AlertBanner.jsx'
import { PageHeader } from '../layout/PageHeader'
import { normalizeRole, ROLES, isCompanyAdmin } from '../data/navigation.js'
import { isCreditEligibleUser, currentUserId } from '../utils/campaignUsers.js'
import {
  fetchCreditAllocations,
  fetchCreditLedger,
  fetchUsers,
  fetchWallet,
  fetchWhatsAppUsage,
} from '../utils/api.js'
import { formatContactCredits } from '../utils/format.js'
import { formatLedgerCreditDelta } from '../utils/creditLedgerDisplay.js'
import { MyCreditsSummary } from '../components/credits/MyCreditsSummary.jsx'
import { CreditsUsageBar } from '../components/credits/CreditsUsageBar.jsx'
import { CreditsStatCard } from '../components/credits/CreditsStatCard.jsx'
import { CreditsTransferChat } from '../components/credits/CreditsTransferChat.jsx'
import { CollapsibleSection } from '../components/ui/CollapsibleSection.jsx'
import { notifyCreditsChanged, useMyCredits } from '../hooks/useMyCredits.js'

const TABS = [
  { id: 'gestion', label: 'Gestión' },
  { id: 'equipo', label: 'Equipo e historial' },
]

export default function CajaCreditosPage() {
  const { companyId, loading: ctxLoading } = useCompany()
  const { user } = useAuth()
  const role = normalizeRole(user?.role)
  const isGerente = isCompanyAdmin(user)
  const isManager = role === ROLES.manager
  const isSdr = role === ROLES.sdr

  const {
    available: myCreditsAvailable,
    allocated: myCreditsAllocated,
    used: myCreditsUsed,
    roleScope: myCreditsScope,
    showCredits: showMyCredits,
    loading: myCreditsLoading,
  } = useMyCredits()

  const [tab, setTab] = useState('gestion')
  const [wallet, setWallet] = useState(null)
  const [users, setUsers] = useState([])
  const [allocations, setAllocations] = useState([])
  const [ledger, setLedger] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const eligibleUsers = useMemo(() => users.filter(isCreditEligibleUser), [users])

  const managers = useMemo(
    () => eligibleUsers.filter((u) => normalizeRole(u.role) === ROLES.manager),
    [eligibleUsers],
  )

  const myUserId = currentUserId(user)

  const transferPeers = useMemo(() => {
    if (!myUserId) return []
    return eligibleUsers.filter((u) => u.id !== myUserId)
  }, [eligibleUsers, myUserId])

  const hasPersonalCupo =
    (isGerente || role === ROLES.owner) && myCreditsScope === 'personal' && myCreditsAllocated > 0
  const canPeerTransfer = (isManager || isSdr || hasPersonalCupo) && Boolean(myUserId)

  const visibleAllocations = useMemo(() => {
    if (isGerente) return allocations
    if ((isManager || isSdr) && myUserId) {
      const peerIds = new Set(transferPeers.map((u) => u.id))
      peerIds.add(myUserId)
      return allocations.filter((a) => peerIds.has(a.seller_id))
    }
    return allocations
  }, [allocations, isGerente, isManager, isSdr, transferPeers, myUserId])

  const myAllocation = useMemo(() => {
    if (!myUserId) return null
    return allocations.find((a) => a.seller_id === myUserId) ?? null
  }, [allocations, myUserId])

  const myAvailable = useMemo(() => {
    if (!myAllocation) return 0
    return Math.max(0, Number(myAllocation.allocated_balance) - Number(myAllocation.used_balance))
  }, [myAllocation])

  const loadAll = useCallback(async () => {
    if (!companyId) return
    setLoading(true)
    setError(null)
    try {
      const [w, a, u, l] = await Promise.all([
        fetchWallet(companyId),
        fetchCreditAllocations(companyId),
        fetchUsers(companyId),
        isGerente ? fetchCreditLedger(companyId) : Promise.resolve([]),
      ])
      setWallet(w)
      setAllocations(Array.isArray(a) ? a : [])
      setUsers(Array.isArray(u) ? u : [])
      setLedger(Array.isArray(l) ? l : [])
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
      notifyCreditsChanged()
    }
  }, [companyId, isGerente])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const [waUsage, setWaUsage] = useState(null)
  useEffect(() => {
    if (!companyId || !isGerente) return
    fetchWhatsAppUsage(companyId).then(setWaUsage).catch(() => {})
  }, [companyId, isGerente])

  const total = wallet?.total_balance ?? 0

  const assignedToManagers = useMemo(() => {
    if (!isGerente) return 0
    const managerIds = new Set(managers.map((u) => u.id))
    return allocations
      .filter((a) => managerIds.has(a.seller_id))
      .reduce((sum, a) => sum + Number(a.allocated_balance || 0), 0)
  }, [allocations, isGerente, managers])

  const assignedToSdrs = useMemo(() => {
    if (!isGerente) return 0
    const sdrIds = new Set(
      eligibleUsers.filter((u) => normalizeRole(u.role) === ROLES.sdr).map((u) => u.id),
    )
    return allocations
      .filter((a) => sdrIds.has(a.seller_id))
      .reduce((sum, a) => sum + Number(a.allocated_balance || 0), 0)
  }, [allocations, eligibleUsers, isGerente])

  const directorAvailable = Math.max(0, total - assignedToManagers - assignedToSdrs)

  const pageDescription = isGerente
    ? 'Pool de la empresa. Asigná créditos a cualquier SDR o Manager desde el chat. 1 crédito = 1 persona en secuencia completa.'
    : isManager
      ? 'Recibís créditos del pool y podés enviarlos a cualquier SDR o Manager. 1 crédito = 1 persona en secuencia completa.'
      : 'Tus créditos de contacto. Podés enviarlos a cualquier compañero SDR o Manager. 1 crédito = 1 persona en secuencia completa.'

  const visibleTabs = isGerente || isManager || isSdr ? TABS : TABS.filter((t) => t.id === 'gestion')

  return (
    <>
      <PageHeader title="Créditos de contacto" description={pageDescription} />

      {waUsage?.over_fair_use ? (
        <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          Este mes {Math.round(waUsage.share * 100)}% de tus secuencias usaron WhatsApp con celular revelado
          (uso razonable del plan: hasta {Math.round(waUsage.fair_use_ratio * 100)}%). Si necesitás más WhatsApp,
          te conviene un plan mayor; escribinos y lo vemos.
        </p>
      ) : null}

      <nav
        className="mb-3 flex gap-1 overflow-x-auto border-b border-nx-border pb-px"
        aria-label="Secciones de créditos"
      >
        {visibleTabs.map((t) => (
          <button
            key={t.id}
            type="button"
            className={['nx-tab shrink-0', tab === t.id ? 'nx-tab-active' : ''].filter(Boolean).join(' ')}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      <AlertBanner message={error} onDismiss={() => setError(null)} />

      {(ctxLoading || loading) && companyId ? (
        <p className="text-sm text-nx-ink/70">Cargando créditos…</p>
      ) : null}

      {!companyId && !ctxLoading ? (
        <p className="rounded-2xl border border-dashed border-nx-border bg-white px-4 py-8 text-center text-sm text-nx-ink">
          Sin empresa seleccionada.
        </p>
      ) : null}

      {tab === 'gestion' ? (
        <div className="space-y-3">
          {showMyCredits && !myCreditsLoading && !ctxLoading ? (
            <section className="nx-fold-panel shrink-0 px-4 py-3 sm:px-5">
              <MyCreditsSummary
                dense
                available={myCreditsAvailable}
                allocated={myCreditsAllocated}
                used={myCreditsUsed}
                roleScope={myCreditsScope}
              />
            </section>
          ) : null}

          {wallet && isGerente ? (
            <CollapsibleSection
              icon="creditos"
              title="Pool de la empresa"
              subtitle={`Disponible para asignar: ${formatContactCredits(directorAvailable)}`}
              badge={formatContactCredits(total)}
              defaultOpen={false}
            >
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl bg-[#F7F4F0] px-4 py-3">
                  <CreditsStatCard
                    label="Pool total"
                    value={formatContactCredits(total)}
                    hint="Cupo comercial de la empresa"
                    accent
                  />
                </div>
                <div className="rounded-xl bg-[#F7F4F0] px-4 py-3">
                  <CreditsStatCard
                    label="En managers"
                    value={formatContactCredits(assignedToManagers)}
                  />
                </div>
                <div className="rounded-xl bg-[#F7F4F0] px-4 py-3">
                  <CreditsStatCard
                    label="En SDRs"
                    value={formatContactCredits(assignedToSdrs)}
                  />
                </div>
              </div>
              <div className="mt-4 max-w-xl">
                <CreditsUsageBar
                  used={assignedToManagers + assignedToSdrs}
                  total={total}
                  label="Pool asignado al equipo"
                />
                <p className="mt-3 text-sm text-nx-ink">
                  Disponible para asignar:{' '}
                  <span className="font-semibold text-nx-brand">
                    {formatContactCredits(directorAvailable)}
                  </span>
                </p>
                {total < 1 ? (
                  <p className="mt-3 text-sm text-nx-ink">
                    El pool está en 0. Pedile a Nexus Support o a operaciones que acrediten créditos.
                  </p>
                ) : null}
              </div>
            </CollapsibleSection>
          ) : null}

          {(isManager || isSdr) && myCreditsAvailable <= 0 && !loading && !myCreditsLoading ? (
            <p className="rounded-xl border border-dashed border-nx-border bg-white px-4 py-3 text-sm text-nx-ink">
              {isManager
                ? 'La directora aún no te asignó créditos de contacto al pool de manager.'
                : 'Tu manager aún no te asignó créditos de contacto.'}
            </p>
          ) : null}

          {isGerente && companyId ? (
            <CreditsTransferChat
              mode="assign"
              companyId={companyId}
              myUserId={myUserId}
              peers={eligibleUsers}
              myAvailable={directorAvailable}
              onTransferred={loadAll}
              title="Asignar créditos al equipo"
              description="Desde el pool sin asignar. Elegí cualquier SDR o Manager, escribí el monto y enviá."
              balanceLabel="Pool disponible"
              emptyPeersTitle="Sin destinatarios"
              emptyPeersHint="Cuando haya SDR o Managers en la empresa, vas a poder asignarles créditos acá."
              sendLabel="Asignar"
            />
          ) : null}

          {canPeerTransfer && companyId && !isGerente ? (
            <CreditsTransferChat
              mode="transfer"
              companyId={companyId}
              myUserId={myUserId}
              peers={transferPeers}
              myAvailable={myAvailable}
              onTransferred={loadAll}
            />
          ) : null}
        </div>
      ) : null}

      {tab === 'equipo' ? (
        <div className="space-y-3">
          <CollapsibleSection
            icon="equipo"
            title="Créditos por usuario"
            subtitle={`${visibleAllocations.length} usuario(s) con asignación`}
            badge={String(visibleAllocations.length)}
            defaultOpen={false}
            scrollBody
          >
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-nx-border text-sm">
                <thead className="text-left text-xs font-semibold uppercase tracking-wide text-nx-ink">
                  <tr>
                    <th className="px-0 py-3 pr-4">Nombre</th>
                    <th className="px-4 py-3">Email</th>
                    <th className="px-4 py-3 text-right">Asignado</th>
                    <th className="px-4 py-3 text-right">Usado</th>
                    <th className="px-4 py-3 text-right">Disponible</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-nx-border text-nx-ink">
                  {visibleAllocations.map((row) => {
                    const available = Number(row.allocated_balance) - Number(row.used_balance)
                    return (
                      <tr key={row.id}>
                        <td className="px-0 py-3 pr-4 font-medium">{row.seller_name}</td>
                        <td className="px-4 py-3 text-nx-ink/80">{row.seller_email}</td>
                        <td className="px-4 py-3 text-right">{formatContactCredits(row.allocated_balance)}</td>
                        <td className="px-4 py-3 text-right">{formatContactCredits(row.used_balance)}</td>
                        <td className="px-4 py-3 text-right">{formatContactCredits(available)}</td>
                      </tr>
                    )
                  })}
                  {visibleAllocations.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-0 py-10 text-sm text-nx-ink">
                        Todavía no hay asignaciones registradas.
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </CollapsibleSection>

          {isGerente ? (
            <CollapsibleSection
              icon="historial"
              title="Historial de movimientos"
              subtitle="Renovaciones, asignaciones y ajustes"
              badge={String(ledger.length)}
              defaultOpen={false}
              scrollBody
            >
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-nx-border text-sm">
                  <thead className="text-left text-xs font-semibold uppercase tracking-wide text-nx-ink">
                    <tr>
                      <th className="px-0 py-3 pr-4">Fecha</th>
                      <th className="px-4 py-3">Tipo</th>
                      <th className="px-4 py-3 text-right">Créditos</th>
                      <th className="px-4 py-3">Detalle</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-nx-border text-nx-ink">
                    {ledger.map((row) => (
                      <tr key={row.id}>
                        <td className="whitespace-nowrap px-0 py-3 pr-4 text-xs text-nx-ink/70">
                          {row.created_at ? new Date(row.created_at).toLocaleString('es-AR') : '—'}
                        </td>
                        <td className="px-4 py-3">{row.kind_label || row.kind}</td>
                        <td className="px-4 py-3 text-right font-medium tabular-nums">
                          {formatLedgerCreditDelta(row)}
                        </td>
                        <td className="px-4 py-3 text-nx-ink/80">{row.note}</td>
                      </tr>
                    ))}
                    {ledger.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="px-0 py-10 text-sm text-nx-ink">
                          Sin movimientos registrados todavía.
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>
            </CollapsibleSection>
          ) : null}
        </div>
      ) : null}
    </>
  )
}
