/** Frontend: burbujas LinkedIn almacenadas con separador ⏵. */

const BUBBLE_SEP = '\n⏵\n'

export function parseLinkedInDraftBubbles(draft) {
  const raw = (draft || '').trim()
  if (!raw) return []
  if (raw.includes(BUBBLE_SEP)) {
    return raw.split(BUBBLE_SEP).map((s) => s.trim()).filter(Boolean)
  }
  if (raw.includes('⏵')) {
    return raw.split('⏵').map((s) => s.trim()).filter(Boolean)
  }
  return [raw]
}

/** Texto a copiar/pegar: mensaje completo (nunca solo el primer bloque). */
export function linkedInClipboardText(draft) {
  const raw = (draft || '').trim()
  if (!raw) return ''
  const bubbles = parseLinkedInDraftBubbles(draft)
  if (bubbles.length <= 1) return raw
  return bubbles.join('\n\n')
}

export function linkedInBubbleHint(draft) {
  void draft
  return ''
}
