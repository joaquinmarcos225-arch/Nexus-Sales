/**
 * Overlay del chrome: degradé rojo/negro estático (sin líneas ni nodos animados).
 *
 * @param {{ variant: 'sidebar' | 'topbar' }} props
 */
export function ChromeWaveOverlay({ variant }) {
  const isTopbar = variant === 'topbar'

  return (
    <div className="nx-chrome-wave-overlay pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      <div
        className="h-full w-full"
        style={{
          background: isTopbar
            ? 'linear-gradient(90deg, rgba(220,38,38,0.14) 0%, rgba(127,29,29,0.06) 42%, rgba(12,6,6,0) 100%)'
            : 'linear-gradient(180deg, rgba(220,38,38,0.14) 0%, rgba(127,29,29,0.06) 42%, rgba(12,6,6,0) 100%)',
        }}
      />
    </div>
  )
}
