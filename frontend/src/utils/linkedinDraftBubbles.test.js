import { describe, expect, it } from 'vitest'
import { linkedInClipboardText, parseLinkedInDraftBubbles } from './linkedinDraftBubbles.js'

describe('linkedInClipboardText', () => {
  it('copia el mensaje completo cuando hay varias burbujas guardadas', () => {
    const draft = 'Hola Vanessa\n⏵\nSoy Joaquín\n⏵\n¿Coordinamos 10 min?'
    expect(linkedInClipboardText(draft)).toBe(
      'Hola Vanessa\n\nSoy Joaquín\n\n¿Coordinamos 10 min?',
    )
  })

  it('no trunca un borrador sin separador', () => {
    const draft = 'Hola Vanessa.\n\nSoy Joaquín de CostGuard.\n\n¿Coordinamos?'
    expect(linkedInClipboardText(draft)).toBe(draft)
    expect(parseLinkedInDraftBubbles(draft)).toHaveLength(1)
  })
})
