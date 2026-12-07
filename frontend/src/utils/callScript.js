const CHANNEL_LABELS = {
  email: 'email',
  linkedin: 'LinkedIn',
  whatsapp: 'WhatsApp',
}

function clip(text, n = 160) {
  const raw = String(text || '').replace(/\s+/g, ' ').trim()
  if (!raw) return ''
  if (raw.length <= n) return raw
  return `${raw.slice(0, n - 1).trim()}…`
}

function firstName(name) {
  const parts = String(name || '').trim().split(/\s+/)
  return parts[0] || 'hola'
}

function channelLabel(channel) {
  const key = String(channel || '').toLowerCase()
  return CHANNEL_LABELS[key] || channel || 'escrito'
}

const WEEKDAY_RE = /\b(lunes|martes|mi[eé]rcoles|jueves|viernes|s[áa]bado|domingo)\b/i

/**
 * Frase de apertura. Nunca el nombre interno de la campaña.
 * Si ya contestó (día / hilo), retomá eso; si no, el producto.
 */
export function callOpenLine({ name, productName, lastInText } = {}) {
  const first = firstName(name)
  const inbound = String(lastInText || '')
    .replace(/^\[[^\]]+\]\s*/gm, '')
    .replace(/\s+/g, ' ')
    .trim()
  const day = inbound.match(WEEKDAY_RE)?.[1]
  if (day) {
    return `Hola ${first}, te llamo por lo del ${day.toLowerCase()}. ¿Tenés un minuto?`
  }
  if (inbound) {
    return `Hola ${first}, te llamo por lo que me escribiste. ¿Tenés un minuto?`
  }
  const product = String(productName || '').trim()
  if (product) {
    return `Hola ${first}, te llamo por ${product}. ¿Tenés un minuto?`
  }
  return `Hola ${first}, te llamo un minuto. ¿Tenés un segundo?`
}

/** Mismo esquema que el backend: guion corto anclado a lo ya escrito. */
export function composeCallScript({
  name,
  companyName,
  role,
  productName,
  value,
  day,
  lastOutChannel,
  lastOutText,
  lastInChannel,
  lastInText,
} = {}) {
  const product = String(productName || '').trim()
  const lines = [`Guion · ${String(name || 'Prospecto').trim()}`, `Empresa: ${String(companyName || '—').trim()}`]
  if (String(role || '').trim()) lines.push(`Rol: ${String(role).trim()}`)
  if (product) lines.push(`Producto: ${product}`)
  if (day) lines.push(`Toque día ${day}`)
  lines.push('')
  lines.push(
    `Abrí: ${callOpenLine({ name, productName: product, lastInText })}`,
  )
  const outSnip = clip(lastOutText)
  if (outSnip) {
    lines.push(`Ya le escribimos por ${channelLabel(lastOutChannel)}: «${outSnip}»`)
  } else {
    lines.push('Todavía no hay un mensaje nuestro en el hilo: presentate y el producto.')
  }
  const inSnip = clip(lastInText)
  if (inSnip) {
    lines.push(`Respondió por ${channelLabel(lastInChannel)}: «${inSnip}»`)
    lines.push('Retomá lo que dijo, no arranques de cero.')
  } else {
    lines.push('No respondió por escrito. Tocá el último mensaje y pedí 15 minutos.')
  }
  const valueSnip = clip(value, 180)
  if (valueSnip) lines.push(`Decí: ${valueSnip}`)
  lines.push('Cierre: ¿agendamos 15 minutos esta semana?')
  return lines.join('\n')
}

export function callablePhoneFromProspect(prospect) {
  for (const raw of [prospect?.landline_phone, prospect?.phone, prospect?.whatsapp]) {
    const display = String(raw || '').trim()
    let digits = display.replace(/\D/g, '')
    if (digits.startsWith('00')) digits = digits.slice(2)
    if (digits.length < 10) continue
    return { display, tel: `tel:+${digits}` }
  }
  return null
}
