import { useEffect, useRef } from 'react'
import { useMyCredits } from './useMyCredits.js'
import { creditAlertLevel } from '../utils/creditLowAlert.js'
import { notifyCreditsLowAlert } from '../utils/desktopNotifications.js'

/** Una sola instancia (AppShell) — evita toasts duplicados. */
let sharedPrevLevel = /** @type {import('../utils/creditLowAlert.js').CreditAlertLevel | null} */ (null)

/**
 * Dispara notificación de escritorio al entrar o al pasar a pocos / cero créditos.
 * Montar una vez en AppShell.
 */
export function useCreditsLowNotify() {
  const { available, roleScope, showCredits, loading } = useMyCredits()
  const prevRef = useRef(sharedPrevLevel)

  useEffect(() => {
    if (!showCredits) {
      sharedPrevLevel = null
      prevRef.current = null
      return
    }
    if (loading) return

    const level = creditAlertLevel(available)
    const prev = sharedPrevLevel ?? prevRef.current

    if (level === 'low' || level === 'empty') {
      const isLogin = prev === null
      const worsened =
        (prev === 'ok' && (level === 'low' || level === 'empty')) ||
        (prev === 'low' && level === 'empty')

      if (isLogin || worsened) {
        notifyCreditsLowAlert({
          available,
          level,
          roleScope,
          reason: isLogin ? 'login' : 'transition',
        })
      }
    }

    sharedPrevLevel = level
    prevRef.current = level
  }, [available, loading, roleScope, showCredits])
}