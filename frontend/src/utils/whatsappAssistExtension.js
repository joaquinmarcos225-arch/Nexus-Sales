/**
 * Bridge Nexus ↔ extensión para WhatsApp Web asistido.
 */
export function isNexusWhatsAppExtensionReady() {
  return (
    typeof window !== 'undefined' &&
    Boolean(
      window.__NEXUS_WHATSAPP_EXTENSION__ ||
        window.__NEXUS_OUTREACH_EXTENSION__ ||
        window.__NEXUS_LINKEDIN_EXTENSION__,
    )
  )
}

export async function fetchExtensionStatus() {
  if (typeof window === 'undefined' || typeof window.nexusExtensionStatus !== 'function') return null
  try {
    return await window.nexusExtensionStatus()
  } catch {
    return null
  }
}

export function describeExtensionStatus(status) {
  const step = status?.step
  if (!step) return { tone: 'muted', text: 'Actualizá la extensión a la última versión para ver su estado.' }
  switch (step) {
    case 'leyendo':
      return {
        tone: 'ok',
        text: `Funcionando: revisa ${status.watch ?? 0} prospectos en WhatsApp Web (${status.matched ?? 0} chats encontrados).`,
      }
    case 'sin_prospectos_wa':
      return { tone: 'ok', text: 'Conectada. Todavía no hay prospectos contactados por WhatsApp para vigilar.' }
    case 'sin_whatsapp_web':
      return { tone: 'warn', text: 'Abrí WhatsApp Web en este mismo Chrome para que Nexus lea las respuestas.' }
    case 'whatsapp_no_listo':
      return { tone: 'warn', text: 'WhatsApp Web está abierto pero no terminó de cargar o no tiene sesión iniciada.' }
    case 'sin_sesion_nexus':
      return { tone: 'warn', text: 'La extensión no ve tu sesión de Nexus. Recargá esta página (F5).' }
    case 'extension_desconectada':
      return { tone: 'warn', text: 'La extensión se actualizó. Recargá esta página (F5).' }
    case 'iniciando':
      return { tone: 'muted', text: 'Arrancando… en unos segundos aparece el estado.' }
    default:
      return { tone: 'warn', text: `Error de la extensión: ${status.error || step}` }
  }
}

export async function armWhatsAppOpenChatViaExtension({
  sendUrl,
  prospectId,
  message,
  phoneDigits,
  prospectName,
}) {
  if (typeof window.nexusWhatsAppArmOpenChat !== 'function') {
    return { ok: false, reason: 'extension_not_ready' }
  }
  try {
    const result = await window.nexusWhatsAppArmOpenChat({
      sendUrl,
      prospectId,
      message,
      phoneDigits,
      prospectName,
    })
    return { ok: true, ...(result && typeof result === 'object' ? result : {}) }
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) }
  }
}

export async function syncWhatsAppPendingToExtension({
  sendUrl,
  message,
  prospectId,
  phoneDigits,
  prospectName,
}) {
  if (typeof window.nexusWhatsAppSetPending !== 'function') {
    return { ok: false }
  }
  try {
    await window.nexusWhatsAppSetPending({
      sendUrl,
      message,
      prospectId,
      phoneDigits,
      prospectName,
    })
    return { ok: true }
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : String(e) }
  }
}
