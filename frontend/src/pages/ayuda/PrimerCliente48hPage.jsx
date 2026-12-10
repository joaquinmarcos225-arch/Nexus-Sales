import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { PageHeader } from '../../layout/PageHeader'
import { useCompany } from '../../context/CompanyContext.jsx'

const STORAGE_PREFIX = 'nexus-48h-v1'

const SECTIONS = [
  {
    id: 'd0-cuenta',
    title: 'Día 0 — Cuenta',
    items: [
      { id: 'login', label: 'Login con usuario real; nombre en Mi perfil' },
      { id: 'tenant', label: 'Empresa / workspace correcto' },
    ],
  },
  {
    id: 'd0-producto',
    title: 'Día 0 — Producto',
    items: [
      { id: 'prod-nombre', label: 'Nombre corto del producto (ej. Patrocinio F1)' },
      { id: 'prod-ficha', label: 'Ficha = patrocinio/partnerships (sin pitch Nexus ajeno)' },
      { id: 'prod-ctx', label: 'Contexto IA de campaña (opcional)' },
    ],
  },
  {
    id: 'd0-campana',
    title: 'Día 0 — Campaña e ICP',
    items: [
      { id: 'camp', label: 'Campaña creada con ese producto' },
      { id: 'icp', label: 'ICP: roles marcas + industria + país' },
      { id: 'seq', label: 'Secuencia acorde (ej. LinkedIn primero si es manual LI)' },
    ],
  },
  {
    id: 'd0-cupo',
    title: 'Día 0 — Cupo',
    items: [{ id: 'creditos', label: 'Créditos / saldo OK para import y secuencia' }],
  },
  {
    id: 'd0-int',
    title: 'Día 0 — Integraciones',
    items: [
      { id: 'google', label: 'Google Gmail + Calendar (si hay mail/reuniones)' },
      { id: 'li-ext', label: 'Extensión LinkedIn activa' },
      { id: 'wa', label: 'WhatsApp QR (solo si usan WA)' },
    ],
  },
  {
    id: 'd0-base',
    title: 'Día 0 — Base',
    items: [{ id: 'base', label: 'Base en Explorar, no como campaña en Campañas' }],
  },
  {
    id: 'd1-li',
    title: 'Día 1 — Smoke LinkedIn',
    items: [
      { id: 'li-cola', label: '1+ prospecto en cola LI coherente con ICP' },
      { id: 'li-copy', label: 'Mensaje leído: suena a patrocinio / partnership' },
      { id: 'li-send', label: 'Contactar → copiar → enviar → tilde manual' },
      { id: 'li-in', label: 'Respondieron probado (si hubo reply)' },
    ],
  },
  {
    id: 'd1-mail',
    title: 'Día 1 — Smoke email / calendario (si aplica)',
    items: [
      { id: 'mail', label: 'D1 email enviado o borrador OK' },
      { id: 'cal', label: 'Reunión / huecos Calendar probados' },
    ],
  },
  {
    id: 'd2',
    title: 'Día 2 — Operación',
    items: [
      { id: 'stall', label: 'Import / oleadas sin stall inesperado' },
      { id: 'fu', label: 'Follow-up retoma hilo (no cold duplicado)' },
    ],
  },
]

function loadState(companyId) {
  try {
    const raw = localStorage.getItem(`${STORAGE_PREFIX}:${companyId || '0'}`)
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

function saveState(companyId, state) {
  try {
    localStorage.setItem(`${STORAGE_PREFIX}:${companyId || '0'}`, JSON.stringify(state))
  } catch {
    /* ignore */
  }
}

export default function PrimerCliente48hPage() {
  const { companyId } = useCompany()
  const [checked, setChecked] = useState(() => loadState(companyId))

  useEffect(() => {
    setChecked(loadState(companyId))
  }, [companyId])

  const toggle = useCallback(
    (id) => {
      setChecked((prev) => {
        const next = { ...prev, [id]: !prev[id] }
        saveState(companyId, next)
        return next
      })
    },
    [companyId],
  )

  const total = SECTIONS.reduce((n, s) => n + s.items.length, 0)
  const done = Object.values(checked).filter(Boolean).length

  return (
    <>
      <PageHeader
        title="Primeras 48 h"
        subtitle="Checklist de arranque — se guarda en este navegador por empresa."
      />
      <p className="mb-4 text-sm text-nx-muted">
        <Link to="/dashboard/go-live" className="font-semibold text-nx-brand underline">
          ← Volver a Go-live
        </Link>
        {' · '}
        Versión equipo en{' '}
        <span className="font-mono text-xs">docs/PRIMER-CLIENTE-48H.md</span>
      </p>

      <div className="mb-4 rounded-xl border border-nx-border bg-nx-card px-4 py-3 text-sm text-nx-ink">
        <strong className="text-nx-brand">F1 / sponsors hoy:</strong> priorizá Día 0 + smoke LinkedIn. Mail y WA
        solo si los usan en el plan.
      </div>

      <p className="mb-6 text-sm text-nx-muted">
        Progreso: <strong className="text-nx-ink">{done}</strong> / {total}
      </p>

      <div className="space-y-6">
        {SECTIONS.map((section) => (
          <section key={section.id} className="nx-card rounded-2xl border border-nx-border p-5">
            <h2 className="text-sm font-semibold text-nx-ink">{section.title}</h2>
            <ul className="mt-3 space-y-2">
              {section.items.map((item) => (
                <li key={item.id}>
                  <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-nx-border/80 px-3 py-2.5 hover:bg-nx-surface/50">
                    <input
                      type="checkbox"
                      className="mt-1 size-4 shrink-0 accent-nx-brand"
                      checked={Boolean(checked[item.id])}
                      onChange={() => toggle(item.id)}
                    />
                    <span className="text-sm text-nx-ink">{item.label}</span>
                  </label>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  )
}