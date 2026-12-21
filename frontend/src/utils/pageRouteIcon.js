/** Icono de NavIcon según ruta (títulos de página). */
export function iconForPathname(pathname) {
  const p = String(pathname || '')

  if (p.startsWith('/soporte/empezar')) return 'educacion'
  if (p.startsWith('/soporte')) return 'soporte'
  if (p.startsWith('/campanas/')) return 'campanas'
  if (p.startsWith('/explorar/pipeline')) return 'pipeline'
  if (p.startsWith('/explorar')) return 'explorar'

  if (p.startsWith('/dashboard')) {
    if (p.includes('/pipeline')) return 'pipeline'
    if (p.includes('/responder')) return 'responder'
    if (p.includes('/go-live')) return 'reuniones'
    if (p.includes('/outreach')) return 'outreach'
    if (p.includes('/meetings')) return 'reuniones'
    if (p.includes('/sourcing')) return 'sourcing'
    if (p.includes('/prospects')) return 'prospectos'
    if (p.includes('/campaigns')) return 'campanas'
    if (p.includes('/equipo')) return 'equipo'
    if (p.includes('/responses')) return 'outreach'
    return 'resumen'
  }

  if (p.startsWith('/configuracion')) return 'config'
  if (p.startsWith('/creditos')) return 'creditos'
  if (p.startsWith('/productos')) return 'productos'
  if (p.startsWith('/equipo')) return 'equipo'
  if (p.startsWith('/operaciones')) return 'operaciones'
  if (p.startsWith('/campanas')) return 'campanas'
  if (p.startsWith('/mi-perfil')) return 'perfil'
  if (p.startsWith('/prospectos')) return 'prospectos'
  if (p.startsWith('/ayuda')) return 'educacion'

  return null
}