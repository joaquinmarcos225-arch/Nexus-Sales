import { formatContactCredits } from './format.js'

/** Tipos que restan créditos (gasto / salida del pool o del usuario). */
const LEDGER_DEBIT_KINDS = new Set([
  'campaign_reserve',
  'followup_reserve',
  'explorar_search',
  'explorar_reveal',
  'allocate_manager',
  'payment_failed',
])

/** Monto con signo para mostrar (API guarda magnitud positiva salvo excepciones). */
export function ledgerSignedAmount(row) {
  const raw = Number(row?.amount) || 0
  if (raw < 0) return raw
  const kind = String(row?.kind || '')
  if (LEDGER_DEBIT_KINDS.has(kind)) return -Math.abs(raw)
  return Math.abs(raw)
}

export function formatLedgerCreditDelta(row) {
  const signed = ledgerSignedAmount(row)
  if (signed === 0) return formatContactCredits(0)
  const prefix = signed > 0 ? '+' : '−'
  return `${prefix}${formatContactCredits(Math.abs(signed))}`
}