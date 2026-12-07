/** Contenedor de revelados (sin secuencia). Distinto de «Secuencias individuales». */
export function isProspectBaseCampaign(campaignOrName) {
  if (campaignOrName && typeof campaignOrName === 'object') {
    const kind = String(campaignOrName.kind || '').trim()
    if (kind === 'prospect_base') return true
  }
  const name = String(
    typeof campaignOrName === 'string'
      ? campaignOrName
      : campaignOrName?.name || '',
  ).trim()
  return name === 'Base de prospectos'
}
