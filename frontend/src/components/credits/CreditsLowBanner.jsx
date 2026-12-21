import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMyCredits } from '../../hooks/useMyCredits.js'
import { creditLowAlertCopy } from '../../utils/creditLowAlert.js'

const DISMISS_KEY = 'nx-credits-low-banner-dismiss'

export function CreditsLowBanner() {
  const { available, roleScope, showCredits, loading } = useMyCredits()
  const [dismissToken, setDismissToken] = useState(() => {
    try {
      return sessionStorage.getItem(DISMISS_KEY) || ''
    } catch {
      return ''
    }
  })

  const alert = useMemo(
    () => (showCredits && !loading ? creditLowAlertCopy({ available, roleScope }) : null),
    [available, loading, roleScope, showCredits],
  )

  if (!alert) return null

  const dismissable = alert.level === 'low'
  const token = `${alert.level}:${available}`
  if (dismissable && dismissToken === token) return null

  const warn = alert.tone === 'warn'

  function dismiss() {
    try {
      sessionStorage.setItem(DISMISS_KEY, token)
    } catch {
      /* ignore */
    }
    setDismissToken(token)
  }

  return (
    <div
      role="alert"
      className={[
        'relative z-10 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b px-4 py-2 sm:px-6',
        warn ? 'border-amber-200 bg-amber-50 text-amber-950' : 'border-rose-200 bg-rose-50 text-rose-950',
      ].join(' ')}
    >
      <p className="min-w-0 text-[13px] leading-snug">
        <span className="font-bold">{alert.title}.</span>{' '}
        <span className="font-medium opacity-90">{alert.detail}</span>
      </p>
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        <Link
          to="/creditos"
          className={`rounded-lg px-3 py-1 text-xs font-semibold text-white ${
            warn ? 'bg-amber-700 hover:bg-amber-800' : 'bg-rose-600 hover:bg-rose-700'
          }`}
        >
          Ver créditos
        </Link>
        {dismissable ? (
          <button
            type="button"
            className="rounded-lg px-2 py-1 text-xs font-medium opacity-80 hover:opacity-100"
            onClick={dismiss}
          >
            Entendido
          </button>
        ) : null}
      </div>
    </div>
  )
}