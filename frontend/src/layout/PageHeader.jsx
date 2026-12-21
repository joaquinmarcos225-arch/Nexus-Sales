import { useLocation } from 'react-router-dom'
import { TitleWithIcon } from '../components/ui/TitleWithIcon.jsx'
import { iconForPathname } from '../utils/pageRouteIcon.js'

/**
 * @param {{ title: string; description?: string; actions?: import('react').ReactNode; kicker?: string; icon?: string | null }} props
 */
export function PageHeader({ title, description, actions = null, kicker = null, icon }) {
  const { pathname } = useLocation()
  const iconName = icon !== undefined ? icon : iconForPathname(pathname)

  return (
    <header className="nx-page-header mb-6 border-b border-nx-border pb-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          {kicker ? (
            <p className="nx-kicker">
              <span className="nx-kicker-dot" aria-hidden />
              {kicker}
            </p>
          ) : null}
          <TitleWithIcon
            as="h1"
            icon={iconName}
            className={[
              'nx-page-title font-semibold tracking-tight text-nx-ink',
              kicker ? 'mt-1 text-2xl' : 'text-2xl sm:text-[1.65rem]',
            ].join(' ')}
          >
            {title}
          </TitleWithIcon>
          {description ? (
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-nx-muted">{description}</p>
          ) : null}
        </div>
        {actions ? (
          <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>
        ) : null}
      </div>
    </header>
  )
}
