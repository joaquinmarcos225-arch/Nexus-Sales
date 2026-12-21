import { NavIcon } from '../../layout/NavIcon.jsx'

/** Badge cuadrado con icono de sidebar (títulos de página / secciones). */
export function TitleIcon({ name, size = 'md' }) {
  if (!name) return null
  const box = size === 'sm' ? 'size-7 rounded-lg' : 'size-9 rounded-xl'
  const glyph = size === 'sm' ? 'size-4' : 'size-5'
  return (
    <span
      className={`flex shrink-0 items-center justify-center border border-nx-border/80 bg-gradient-to-br from-white to-nx-card-muted text-nx-brand shadow-sm ${box}`}
      aria-hidden
    >
      <NavIcon name={name} className={glyph} />
    </span>
  )
}

export function TitleWithIcon({ icon, children, as: Tag = 'span', className = '' }) {
  if (!icon) {
    return <Tag className={className}>{children}</Tag>
  }
  return (
    <Tag className={`flex min-w-0 items-center gap-2.5 ${className}`.trim()}>
      <TitleIcon name={icon} />
      <span className="min-w-0">{children}</span>
    </Tag>
  )
}