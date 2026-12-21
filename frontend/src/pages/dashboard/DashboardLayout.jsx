import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { TitleWithIcon } from '../../components/ui/TitleWithIcon.jsx'
import { iconForPathname } from '../../utils/pageRouteIcon.js'

const TABS = [
  { to: '/dashboard', label: 'Resumen', end: true },
  { to: '/dashboard/outreach', label: 'Outreach', end: true },
  { to: '/dashboard/go-live', label: 'Go-live' },
]

function tabClass({ isActive }) {
  return ['nx-tab shrink-0', isActive ? 'nx-tab-active' : ''].filter(Boolean).join(' ')
}

function consoleHeader(pathname) {
  if (pathname.startsWith('/dashboard/outreach')) {
    return {
      title: 'Outreach',
      description: 'Volumen outbound y qué canal convierte (respuestas y reuniones).',
    }
  }
  if (pathname.startsWith('/dashboard/go-live')) {
    return { title: 'Go-live', description: null }
  }
  return { title: 'Consola', description: null }
}

export default function DashboardLayout() {
  const { pathname } = useLocation()
  const { title, description } = consoleHeader(pathname)
  const icon = iconForPathname(pathname) || 'resumen'

  return (
    <div className="space-y-6">
      <header className="border-b border-nx-border pb-5">
        <TitleWithIcon
          as="h1"
          icon={icon}
          className="text-2xl font-semibold tracking-tight text-nx-ink sm:text-[1.65rem]"
        >
          {title}
        </TitleWithIcon>
        {description ? (
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-nx-muted">{description}</p>
        ) : null}
      </header>
      <nav
        className="flex gap-1 overflow-x-auto border-b border-nx-border pb-px"
        aria-label="Secciones de consola"
      >
        {TABS.map((tab) => (
          <NavLink key={tab.to} to={tab.to} end={tab.end} className={tabClass}>
            {tab.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  )
}
