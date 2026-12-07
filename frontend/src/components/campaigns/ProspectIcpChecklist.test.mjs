import test from 'node:test'
import assert from 'node:assert/strict'

/**
 * Smoke de estados del checklist (sin render React).
 */
function mapStates(items) {
  return Object.fromEntries(items.map((i) => [i.key, i.state]))
}

test('icp checklist states cover match mismatch unknown', () => {
  const items = [
    { key: 'industry', state: 'match' },
    { key: 'role', state: 'mismatch' },
    { key: 'country', state: 'unknown' },
  ]
  const m = mapStates(items)
  assert.equal(m.industry, 'match')
  assert.equal(m.role, 'mismatch')
  assert.equal(m.country, 'unknown')
})

test('display score only when flag set', () => {
  const show = (p) =>
    Boolean(p.icp_fit_score_displayable && typeof p.icp_fit_score === 'number')
  assert.equal(show({ icp_fit_score_displayable: true, icp_fit_score: 72 }), true)
  assert.equal(show({ icp_fit_score_displayable: false, icp_fit_score: 72 }), false)
  assert.equal(show({ icp_fit_score_displayable: true, icp_fit_score: null }), false)
})
