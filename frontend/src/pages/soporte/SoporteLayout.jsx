import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { TitleWithIcon } from '../../components/ui/TitleWithIcon.jsx'

function tabClass({ isActive }) {
  return ['nx-tab shrink-0', isActive ? 'nx-tab-active' : ''].filter(Boolean).join(' ')
}

export default function SoporteLayout() {
  const { pathname } = useLocation()
  const isEmpezar = pathname.includes('/empezar')
  const isProblemas = pathname.includes('/problemas')

  return (
    <div className="mx-auto flex h-[calc(100dvh-5.25rem)] max-w-3xl flex-col gap-3 max-sm:h-[calc(100dvh-6.5rem)]">
      <header className="shrink-0">
        <p className="text-[10px] font-bold uppercase tracking-wide text-nx-brand">Ayuda</p>
        <TitleWithIcon
          as="h1"
          icon={isEmpezar ? 'educacion' : isProblemas ? 'educacion' : 'soporte'}
          className="mt-0.5 text-xl font-semibold text-nx-ink sm:text-2xl"
        >
          {isEmpezar ? 'Empezá a usar Nexus' : isProblemas ? 'Problemas frecuentes' : 'Soporte'}
        </TitleWithIcon>
        <p className="mt-1 text-sm text-nx-muted">
          {isEmpezar
            ? 'Conectá canales, cargá tu producto y empezá a prospectar.'
            : isProblemas
              ? 'Gmail, secuencias, WhatsApp y Search — pasos rápidos.'
              : 'Chat privado con el equipo de Nexus.'}
        </p>
        <nav
          className="mt-4 flex gap-1 overflow-x-auto border-b border-nx-border pb-px"
          aria-label="Secciones de ayuda"
        >
          <NavLink to="/soporte" end className={tabClass}>
            Soporte
          </NavLink>
          <NavLink to="/soporte/empezar" className={tabClass}>
            Empezá a usar Nexus
          </NavLink>
          <NavLink to="/soporte/problemas" className={tabClass}>
            Problemas frecuentes
          </NavLink>
        </nav>
      </header>

      <div className="flex min-h-0 flex-1 flex-col">
        <Outlet />
      </div>
    </div>
  )
}