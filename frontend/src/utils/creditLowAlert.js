/** Umbrales de aviso de créditos Nexus (disponibles para usar / asignar). */
export const CREDITS_LOW_THRESHOLD = 15

/** @typedef {'ok' | 'low' | 'empty'} CreditAlertLevel */

/** @returns {CreditAlertLevel} */
export function creditAlertLevel(available) {
  const n = Number(available) || 0
  if (n <= 0) return 'empty'
  if (n <= CREDITS_LOW_THRESHOLD) return 'low'
  return 'ok'
}

/**
 * @param {{ available: number, roleScope?: string }} opts
 * @returns {{ level: CreditAlertLevel, title: string, detail: string, tone: 'warn' | 'danger' } | null}
 */
export function creditLowAlertCopy({ available, roleScope = 'personal' }) {
  const level = creditAlertLevel(available)
  if (level === 'ok') return null

  const n = Math.max(0, Number(available) || 0)
  const director = roleScope === 'director_pool'

  if (level === 'empty') {
    return {
      level,
      tone: 'danger',
      title: director ? 'Pool sin créditos' : 'Sin créditos',
      detail: director
        ? 'No hay créditos para asignar. Pedí recarga a Soporte u operaciones.'
        : 'No te quedan créditos para revelar contactos o sumar campañas. Pedile a tu directora o a Soporte.',
    }
  }

  return {
    level,
    tone: 'warn',
    title: 'Quedan pocos créditos',
    detail: director
      ? `Quedan ${n} en el pool para asignar. Planificá recarga antes de quedarte en cero.`
      : `Te quedan ${n}. Revelar en Explorar o ampliar una campaña puede agotarlos.`,
  }
}