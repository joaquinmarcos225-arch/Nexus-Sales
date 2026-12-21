import { useEffect, useState } from 'react'
import { Outlet } from 'react-router-dom'
import { useAppViewportSize } from '../hooks/useAppViewportSize.js'
import { useMediaQuery } from '../hooks/useMediaQuery.js'
import { useSidebarCollapsed } from '../hooks/useSidebarCollapsed.js'
import { ConnectionAlertsBanner } from '../components/ConnectionAlertsBanner.jsx'
import { CreditsLowBanner } from '../components/credits/CreditsLowBanner.jsx'
import { useCreditsLowNotify } from '../hooks/useCreditsLowNotify.js'
import { TutorialOverlay } from '../components/tutorial/TutorialOverlay.jsx'
import { Header } from './Header'
import { Sidebar } from './Sidebar'

/** Ventana estrecha o mitad de pantalla: menú overlay (no sidebar fijo que coma ancho). */
const COMPACT_NAV = '(max-width: 1399px)'

export function AppShell() {
  useAppViewportSize()
  useCreditsLowNotify()
  const [mobileOpen, setMobileOpen] = useState(false)
  const { collapsed, setCollapsed, toggle } = useSidebarCollapsed()
  const compactNav = useMediaQuery(COMPACT_NAV)

  useEffect(() => {
    const onNeedNav = () => {
      if (compactNav) setMobileOpen(true)
      setCollapsed(false)
    }
    window.addEventListener('nx:tutorial-need-nav', onNeedNav)
    return () => window.removeEventListener('nx:tutorial-need-nav', onNeedNav)
  }, [compactNav, setCollapsed])

  // En drawer siempre expandido con labels; no el rail de iconos.
  const effectiveCollapsed = compactNav ? false : collapsed
  const desktopSidebarWidth = effectiveCollapsed ? 'w-14' : 'w-56'

  return (
    <div
      className={[
        'nx-app-shell relative flex h-full min-h-0 w-full min-w-0 max-w-full overflow-hidden',
        effectiveCollapsed ? 'nx-app-shell--sidebar-collapsed' : 'nx-app-shell--sidebar-expanded',
        compactNav ? 'nx-app-shell--compact-nav' : '',
      ].join(' ')}
    >
      <div className="nx-chrome-l pointer-events-none absolute inset-0 z-0" aria-hidden />

      {mobileOpen && compactNav ? (
        <button
          type="button"
          className="fixed inset-0 z-40 bg-zinc-900/40 2xl:hidden"
          aria-label="Cerrar menú"
          onClick={() => setMobileOpen(false)}
        />
      ) : null}

      {compactNav ? (
        <div
          className={[
            'nx-sidebar-drawer nx-chrome-surface fixed inset-y-0 left-0 z-50 flex w-56 max-h-[var(--nx-app-h,100%)] flex-col overflow-hidden shadow-2xl transition-transform duration-300 ease-in-out',
            mobileOpen ? 'translate-x-0' : '-translate-x-full pointer-events-none',
          ].join(' ')}
          aria-hidden={!mobileOpen}
        >
          <Sidebar collapsed={false} onNavigate={() => setMobileOpen(false)} />
        </div>
      ) : (
        <div
          className={[
            'relative z-30 sticky top-0 flex h-full max-h-full min-h-0 shrink-0 flex-col overflow-hidden',
            desktopSidebarWidth,
          ].join(' ')}
        >
          <Sidebar collapsed={effectiveCollapsed} onNavigate={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="relative z-20 flex min-h-0 min-w-0 w-full max-w-full flex-1 flex-col overflow-hidden">
        <Header
          collapsed={effectiveCollapsed}
          compactNav={compactNav}
          onMenuClick={() => setMobileOpen(true)}
          onToggleSidebar={toggle}
        />
        <ConnectionAlertsBanner />
        <CreditsLowBanner />
        <main className="nx-main-surface relative z-10 min-h-0 w-full min-w-0 flex-1 overflow-y-auto overflow-x-auto p-3 pb-[max(1rem,env(safe-area-inset-bottom))] sm:p-5 lg:p-8">
          <div className="mx-auto w-full min-w-0 max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
      <TutorialOverlay />
    </div>
  )
}
