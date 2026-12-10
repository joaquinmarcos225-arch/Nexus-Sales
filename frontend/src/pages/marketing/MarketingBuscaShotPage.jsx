import { ProspectQuotaBar } from '../../components/campaigns/ProspectQuotaBar.jsx'
import { CampaignSourcingStatus } from '../../components/campaigns/CampaignSourcingStatus.jsx'

/**
 * Ruta pública solo para exportar assets de marketing (barra Meta ICP real).
 * No requiere login.
 */
export default function MarketingBuscaShotPage() {
  const target = 250
  return (
    <div className="min-h-screen bg-[#f1f5f9] p-8">
      <div
        id="shot"
        className="mx-auto w-full max-w-xl rounded-2xl bg-[#f1f5f9] p-1"
        data-marketing-shot="busca"
      >
        <div className="space-y-3 rounded-xl border border-nx-border bg-nx-card px-4 py-3 shadow-sm">
          <ProspectQuotaBar
            current={target}
            target={target}
            hint="Meta de búsqueda ICP (cuántos contactos querés encontrar). No baja si eliminás alguno de la lista."
          />
          <CampaignSourcingStatus
            compact
            status={{
              state: 'complete',
              imported: target,
              target,
              message: `Cupo completo (${target}/${target}). Nexus puede seguir con outreach sobre los importados.`,
            }}
          />
        </div>
      </div>
    </div>
  )
}