/** Contenedor «Postergados» por vendedor: cuentas que pidieron que les escriban más adelante. */
export function isPostergadosCampaign(campaign) {
  return String(campaign?.kind || '') === 'postergados'
}
