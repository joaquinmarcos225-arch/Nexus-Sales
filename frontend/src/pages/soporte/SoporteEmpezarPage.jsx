import { Link } from 'react-router-dom'
import { OnboardingProspectarPanel } from '../../components/soporte/OnboardingProspectarPanel.jsx'

export default function SoporteEmpezarPage() {
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto pb-2">
      <section className="nx-fold-panel overflow-hidden rounded-2xl border border-nx-border bg-nx-card shadow-sm">
        <OnboardingProspectarPanel embedded />
      </section>
      <p className="mt-4 text-center text-xs text-nx-muted">
        ¿Algo no te sale?{' '}
        <Link to="/soporte" className="font-semibold text-nx-brand underline-offset-2 hover:underline">
          Escribinos en Soporte
        </Link>
      </p>
    </div>
  )
}