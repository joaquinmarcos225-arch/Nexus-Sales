import { prospectChannelAvailability } from '../../utils/prospectStoredChannels.js'

/**
 * Presencia de canales: siempre Mail / LinkedIn / WhatsApp → Sí o No.
 * No revela valores (evita gastar enrich de antemano).
 * WhatsApp = Sí también si Prospeo marcó celular disponible sin revelarlo aún.
 */
export function ProspectStoredChannels({ prospect, className = '' }) {
  const ch = prospectChannelAvailability(prospect)
  const rows = [
    { key: 'mail', label: 'Mail', value: ch.mail ? 'Sí' : 'No' },
    { key: 'linkedin', label: 'LinkedIn', value: ch.linkedin ? 'Sí' : 'No' },
    { key: 'whatsapp', label: 'WhatsApp', value: ch.number ? 'Sí' : 'No' },
  ]

  return (
    <div className={`space-y-0.5 text-[10px] leading-snug text-nx-ink/75 ${className}`.trim()}>
      {rows.map((row) => (
        <p key={row.key} className="truncate max-w-[16rem]">
          <span className="font-medium text-nx-ink/45">{row.label}:</span>{' '}
          <span className={row.value === 'Sí' ? 'font-semibold text-nx-ink/85' : 'text-nx-muted'}>
            {row.value}
          </span>
        </p>
      ))}
    </div>
  )
}
