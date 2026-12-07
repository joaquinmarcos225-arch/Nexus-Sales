/** Helpers puros — tracking de secuencia (toques omitidos sin contacto). */

export const SEQUENCE_OMIT_STATUS_LABEL = 'Omitido · sin contacto'

export function isOmittedSequenceStep(step) {
  return step?.touch_status === 'omitido' || step?.status === 'skipped'
}

export function sequenceOmitBadgeLabel(step) {
  if (!isOmittedSequenceStep(step)) {
    return step?.status_label || step?.touch_status || ''
  }
  return step?.status_label || SEQUENCE_OMIT_STATUS_LABEL
}

export function sequenceOmitSummaryText(step) {
  if (!isOmittedSequenceStep(step)) {
    return null
  }
  const summary = (step?.omit_summary || '').trim()
  if (summary) {
    return summary
  }
  const reason = (step?.skip_reason || '').trim()
  return reason ? reason.replace(/_/g, ' ') : null
}

export function showNoContactAttemptedNotice(step) {
  return isOmittedSequenceStep(step) && step?.contact_attempted === false
}

export function sequenceOmitInterventionHint(step) {
  if (!isOmittedSequenceStep(step) || !step?.needs_sdr_action) {
    return null
  }
  return 'Requiere intervención tuya: completá el dato del canal o seguí manualmente.'
}
