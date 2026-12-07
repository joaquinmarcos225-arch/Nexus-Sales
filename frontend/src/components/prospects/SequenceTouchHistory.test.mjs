import assert from 'node:assert/strict'
import test from 'node:test'

import {
  SEQUENCE_OMIT_STATUS_LABEL,
  isOmittedSequenceStep,
  sequenceOmitBadgeLabel,
  sequenceOmitInterventionHint,
  sequenceOmitSummaryText,
  showNoContactAttemptedNotice,
} from './sequenceOmitStepUi.js'

test('isOmittedSequenceStep detects omitido and skipped', () => {
  assert.equal(isOmittedSequenceStep({ touch_status: 'omitido', status: 'skipped' }), true)
  assert.equal(isOmittedSequenceStep({ touch_status: 'enviado', status: 'sent' }), false)
})

test('sequenceOmitBadgeLabel prefers backend status_label', () => {
  const step = {
    touch_status: 'omitido',
    status: 'skipped',
    status_label: SEQUENCE_OMIT_STATUS_LABEL,
  }
  assert.equal(sequenceOmitBadgeLabel(step), SEQUENCE_OMIT_STATUS_LABEL)
})

test('sequenceOmitSummaryText uses omit_summary from tracking API', () => {
  const step = {
    touch_status: 'omitido',
    status: 'skipped',
    omit_summary: 'Nexus no envió mensaje; completá LinkedIn.',
    skip_reason: 'linkedin_sin_dato',
  }
  assert.equal(sequenceOmitSummaryText(step), 'Nexus no envió mensaje; completá LinkedIn.')
})

test('showNoContactAttemptedNotice only when contact_attempted is false', () => {
  assert.equal(
    showNoContactAttemptedNotice({
      touch_status: 'omitido',
      status: 'skipped',
      contact_attempted: false,
    }),
    true,
  )
  assert.equal(
    showNoContactAttemptedNotice({
      touch_status: 'omitido',
      status: 'skipped',
      contact_attempted: true,
    }),
    false,
  )
})

test('sequenceOmitInterventionHint when needs_sdr_action', () => {
  const step = {
    touch_status: 'omitido',
    status: 'skipped',
    needs_sdr_action: true,
  }
  assert.match(sequenceOmitInterventionHint(step), /intervención tuya/i)
  assert.equal(
    sequenceOmitInterventionHint({ ...step, needs_sdr_action: false }),
    null,
  )
})
