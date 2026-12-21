import { describe, expect, it } from 'vitest'
import { formatLedgerCreditDelta, ledgerSignedAmount } from './creditLedgerDisplay.js'

describe('creditLedgerDisplay', () => {
  it('resta reservas y explorar', () => {
    expect(ledgerSignedAmount({ kind: 'campaign_reserve', amount: 5 })).toBe(-5)
    expect(ledgerSignedAmount({ kind: 'explorar_reveal', amount: 1 })).toBe(-1)
    expect(formatLedgerCreditDelta({ kind: 'explorar_search', amount: 1 })).toMatch(/^−/)
  })

  it('suma renovaciones y devoluciones', () => {
    expect(ledgerSignedAmount({ kind: 'plan_renewal', amount: 100 })).toBe(100)
    expect(formatLedgerCreditDelta({ kind: 'campaign_release', amount: 3 })).toMatch(/^\+/)
  })

  it('respeta amount negativo del backend', () => {
    expect(ledgerSignedAmount({ kind: 'plan_expiry', amount: -12 })).toBe(-12)
  })
})