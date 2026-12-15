/** Gmail+Calendar o Microsoft 365 cubren mail + agenda para go-live. */

export function integrationVerifyOk(row) {
  if (!row || typeof row !== 'object') return false
  const st = String(row.effective_status || '').toLowerCase()
  if (st === 'functional' || st === 'connected') return true
  if (row.api_reachable && !row.requires_reconnect) return true
  return Boolean(row.connected)
}

export function mailAndCalendarReady(googleVerify, microsoftVerify) {
  const googleReady =
    integrationVerifyOk(googleVerify?.gmail) &&
    integrationVerifyOk(googleVerify?.google_calendar)

  const msMail = integrationVerifyOk(microsoftVerify?.microsoft_mail)
  const msCal = integrationVerifyOk(microsoftVerify?.microsoft_calendar)
  const microsoftReady = msMail && msCal

  return { ready: googleReady || microsoftReady, googleReady, microsoftReady }
}

export const MAIL_CALENDAR_GO_LIVE_ITEM = {
  label: 'Correo + agenda (Google o Microsoft 365)',
  hint: 'Conectá Gmail + Calendar o Microsoft 365 en Integraciones (emails automáticos y reuniones).',
  to: '/configuracion/integraciones',
}