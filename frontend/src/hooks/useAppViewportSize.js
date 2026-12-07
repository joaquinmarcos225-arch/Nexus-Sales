import { useEffect } from 'react'

/** Aplica alto/ancho real de la ventana (no 100vh del monitor). */
export function applyAppViewportSize() {
  if (typeof window === 'undefined') return
  const root = document.documentElement
  const h = window.visualViewport?.height ?? window.innerHeight
  const w = window.visualViewport?.width ?? window.innerWidth
  root.style.setProperty('--nx-app-h', `${Math.round(h)}px`)
  root.style.setProperty('--nx-app-w', `${Math.round(w)}px`)
}

/**
 * Sincroniza --nx-app-h / --nx-app-w con el tamaño real de la ventana.
 * Evita que 100dvh/100vh queden desfasados al compartir pantalla o usar mitades de Windows.
 */
export function useAppViewportSize() {
  useEffect(() => {
    applyAppViewportSize()
    window.addEventListener('resize', applyAppViewportSize)
    window.addEventListener('orientationchange', applyAppViewportSize)
    window.visualViewport?.addEventListener('resize', applyAppViewportSize)
    window.visualViewport?.addEventListener('scroll', applyAppViewportSize)
    return () => {
      window.removeEventListener('resize', applyAppViewportSize)
      window.removeEventListener('orientationchange', applyAppViewportSize)
      window.visualViewport?.removeEventListener('resize', applyAppViewportSize)
      window.visualViewport?.removeEventListener('scroll', applyAppViewportSize)
    }
  }, [])
}
