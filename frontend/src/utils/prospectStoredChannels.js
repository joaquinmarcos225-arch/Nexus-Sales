/** Canales ya guardados en el prospecto (solo lectura; no implica enrich). */

export function displayProspectContactField(value) {
  const s = String(value || '').trim()
  if (!s || s === '—' || s.toLowerCase() === 'null' || s.toLowerCase() === 'undefined') {
    return ''
  }
  return s
}

export function prospectStoredWhatsApp(prospect) {
  return (
    displayProspectContactField(prospect?.whatsapp) ||
    displayProspectContactField(prospect?.phone) ||
    ''
  )
}

export function prospectStoredLinkedIn(prospect) {
  const raw = displayProspectContactField(prospect?.linkedin_url)
  if (!raw) return { href: '', label: '' }
  try {
    const withProto = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`
    const u = new URL(withProto)
    if (!/linkedin\.com$/i.test(u.hostname) && !/\.linkedin\.com$/i.test(u.hostname)) {
      return { href: '', label: raw }
    }
    return { href: u.toString(), label: raw }
  } catch {
    return { href: '', label: raw }
  }
}

/** True si hay mail guardado (sin revelar el valor al caller de availability). */
export function prospectHasMail(prospect) {
  return Boolean(displayProspectContactField(prospect?.email))
}

/** True si hay LinkedIn guardado. */
export function prospectHasLinkedIn(prospect) {
  return Boolean(prospectStoredLinkedIn(prospect).href)
}

/**
 * True si hay número usable O si el origen marcó celular disponible sin revelarlo aún
 * (mobile_verification === 'available' / phone_source prospeo_available).
 */
export function prospectHasNumber(prospect) {
  if (prospectStoredWhatsApp(prospect)) return true
  const ver = String(prospect?.mobile_verification || '')
    .trim()
    .toLowerCase()
  if (ver === 'available' || ver === 'verified' || ver === 'unverified') return true
  const src = String(prospect?.phone_source || '')
    .trim()
    .toLowerCase()
  if (src === 'prospeo_available' || src === 'prospeo_pending' || src.endsWith('_available')) {
    return true
  }
  return false
}

/** Presencia de canales sin revelar valores (Mail / LinkedIn / Número: sí). */
export function prospectChannelAvailability(prospect) {
  const mail = prospectHasMail(prospect)
  const linkedin = prospectHasLinkedIn(prospect)
  const number = prospectHasNumber(prospect)
  return {
    mail,
    linkedin,
    number,
    hasAny: Boolean(mail || linkedin || number),
  }
}

export function prospectStoredChannels(prospect) {
  const email = displayProspectContactField(prospect?.email)
  const whatsapp = prospectStoredWhatsApp(prospect)
  const li = prospectStoredLinkedIn(prospect)
  const availability = prospectChannelAvailability(prospect)
  return {
    email,
    whatsapp,
    linkedinHref: li.href,
    linkedinLabel: li.label || li.href,
    hasAny: availability.hasAny || Boolean(email || whatsapp || li.href),
    availability,
  }
}
