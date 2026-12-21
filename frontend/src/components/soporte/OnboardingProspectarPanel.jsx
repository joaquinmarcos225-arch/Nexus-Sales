import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useCompany } from '../../context/CompanyContext.jsx'
import { TitleWithIcon } from '../ui/TitleWithIcon.jsx'

const STORAGE_PREFIX = 'nexus-onboard-prospectar-v1'
const ACTIVE_PREFIX = 'nexus-onboard-prospectar-active-v1'

const STEPS = [
  {
    id: 'correo',
    n: 1,
    icon: 'config',
    title: 'Conectá correo y calendario',
    bullets: [
      'Configuración → Integraciones.',
      'Microsoft 365 (Outlook) o Google: un solo botón para mail y calendario.',
    ],
    ready: 'Listo cuando mail y calendario figuran conectados.',
    to: '/configuracion/integraciones',
    cta: 'Integraciones',
  },
  {
    id: 'whatsapp',
    n: 2,
    icon: 'whatsapp',
    title: 'Conectá WhatsApp',
    bullets: ['En la misma pantalla de Integraciones.', 'Seguí el QR o el paso que te muestra Nexus.'],
    ready: 'Listo cuando WhatsApp aparece conectado.',
    to: '/configuracion/integraciones',
    cta: 'WhatsApp',
  },
  {
    id: 'producto',
    n: 3,
    icon: 'productos',
    title: 'Agregá tu producto',
    bullets: ['Productos/Servicios → nuevo producto.', 'Nombre corto y qué vendés (lo usa la IA en los mensajes).'],
    ready: 'Listo cuando tenés al menos un producto cargado.',
    to: '/productos',
    cta: 'Productos',
  },
  {
    id: 'explorar',
    n: 4,
    icon: 'explorar',
    title: 'Importá prospectos',
    bullets: ['Explorar: definí a quién buscás.', 'Importá los contactos que quieras contactar.'],
    ready: 'Listo cuando tenés personas en tu lista de Explorar.',
    to: '/explorar',
    cta: 'Explorar',
  },
  {
    id: 'campana',
    n: 5,
    icon: 'campanas',
    title: 'Creá tu campaña',
    bullets: [
      'Campañas → nueva campaña.',
      'Elegí tu producto y los canales (mail, WhatsApp, LinkedIn).',
      'LinkedIn es asistido: copiás y enviás vos en LinkedIn (modo seguro).',
    ],
    ready: 'Listo cuando la campaña está creada con tu producto.',
    to: '/campanas',
    cta: 'Campañas',
  },
  {
    id: 'secuencia',
    n: 6,
    icon: 'outreach',
    title: 'Iniciá la secuencia',
    bullets: [
      'Abrí la campaña y sumá los prospectos importados.',
      'Iniciar secuencia: Nexus arma los toques; vos enviás donde el canal lo pida.',
    ],
    ready: 'Listo cuando ves la cola de outreach y los primeros toques.',
    to: '/campanas',
    cta: 'Ir a campañas',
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

function loadActiveIndex(companyId) {
  try {
    const raw = localStorage.getItem(`${ACTIVE_PREFIX}:${companyId || '0'}`)
    const n = Number(raw)
    if (Number.isFinite(n) && n >= 0 && n < STEPS.length) return n
  } catch {
    /* ignore */
  }
  return 0
}

function saveActiveIndex(companyId, index) {
  try {
    localStorage.setItem(`${ACTIVE_PREFIX}:${companyId || '0'}`, String(index))
  } catch {
    /* ignore */
  }
}

export function OnboardingProspectarPanel({ embedded = false }) {
  const { companyId } = useCompany()
  const [open, setOpen] = useState(true)
  const [checked, setChecked] = useState(() => loadState(companyId))
  const [activeIndex, setActiveIndex] = useState(() => loadActiveIndex(companyId))

  useEffect(() => {
    setChecked(loadState(companyId))
    setActiveIndex(loadActiveIndex(companyId))
  }, [companyId])

  const markDone = useCallback(
    (id) => {
      setChecked((prev) => {
        if (prev[id]) return prev
        const next = { ...prev, [id]: true }
        saveState(companyId, next)
        return next
      })
    },
    [companyId],
  )

  const goTo = useCallback(
    (index) => {
      const clamped = Math.max(0, Math.min(STEPS.length - 1, index))
      setActiveIndex(clamped)
      saveActiveIndex(companyId, clamped)
    },
    [companyId],
  )

  const done = STEPS.filter((s) => checked[s.id]).length
  const step = STEPS[activeIndex]
  const stepDone = Boolean(checked[step.id])
  const atStart = activeIndex === 0
  const atEnd = activeIndex === STEPS.length - 1

  const bodyOpen = embedded || open

  const wizard = (
        <div className="px-3 pb-4 pt-3 sm:px-4">
          {!embedded ? (
            <p className="mb-2 text-center text-xs text-nx-muted">
              {done}/{STEPS.length} pasos hechos · en este navegador
            </p>
          ) : null}
          <div className="flex items-center justify-center gap-1 sm:gap-1.5" role="tablist" aria-label="Pasos">
            {STEPS.map((s, idx) => {
              const isActive = idx === activeIndex
              const isDone = Boolean(checked[s.id])
              return (
                <button
                  key={s.id}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  aria-label={`Paso ${s.n}: ${s.title}${isDone ? ', hecho' : ''}`}
                  title={s.title}
                  onClick={() => goTo(idx)}
                  className={[
                    'flex size-8 shrink-0 items-center justify-center rounded-full text-xs font-bold transition sm:size-9 sm:text-sm',
                    isActive
                      ? 'bg-nx-brand text-white ring-2 ring-nx-brand/30 ring-offset-2'
                      : isDone
                        ? 'bg-emerald-600 text-white'
                        : 'bg-white text-nx-muted border border-nx-border hover:border-nx-brand/40',
                  ].join(' ')}
                >
                  {isDone && !isActive ? '✓' : s.n}
                </button>
              )
            })}
          </div>
          <div className="mt-2 flex justify-center gap-0.5" aria-hidden>
            {STEPS.slice(0, -1).map((s, idx) => (
              <span
                key={`seg-${s.id}`}
                className={[
                  'h-0.5 w-4 rounded-full sm:w-6',
                  checked[s.id] ? 'bg-emerald-400' : idx < activeIndex ? 'bg-nx-brand/40' : 'bg-nx-border',
                ].join(' ')}
              />
            ))}
          </div>

          <p className="mt-3 text-center text-[11px] font-medium text-nx-muted">
            Paso {step.n} de {STEPS.length}
          </p>

          <article
            className={[
              'mt-2 rounded-xl border bg-white p-4',
              stepDone ? 'border-emerald-200/80 bg-emerald-50/25' : 'border-nx-border',
            ].join(' ')}
          >
            <div className="flex flex-wrap items-start justify-between gap-2">
              <TitleWithIcon as="h3" icon={step.icon} className="min-w-0 flex-1 text-sm font-semibold text-nx-ink">
                {step.title}
              </TitleWithIcon>
              <Link
                to={step.to}
                className="shrink-0 rounded-lg border border-nx-brand/30 bg-white px-2.5 py-1 text-xs font-semibold text-nx-brand hover:bg-nx-brand/5"
              >
                {step.cta} →
              </Link>
            </div>
            <ul className="mt-2 list-inside list-disc space-y-0.5 text-xs text-nx-muted">
              {step.bullets.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
            <p className="mt-2 text-[11px] font-medium text-nx-ink/80">{step.ready}</p>

            <div className="mt-4 flex items-center justify-between gap-2 border-t border-nx-border/60 pt-3">
              <button
                type="button"
                disabled={atStart}
                onClick={() => goTo(activeIndex - 1)}
                className="rounded-lg border border-nx-border px-3 py-1.5 text-xs font-semibold text-nx-ink hover:bg-nx-card-muted disabled:opacity-40"
              >
                ← Anterior
              </button>
              <button
                type="button"
                onClick={() => {
                  markDone(step.id)
                  if (!atEnd) goTo(activeIndex + 1)
                }}
                className="rounded-lg bg-nx-brand px-4 py-1.5 text-xs font-semibold text-white hover:opacity-90"
              >
                {atEnd ? (stepDone ? 'Guía completa' : 'Listo') : 'Siguiente →'}
              </button>
            </div>
          </article>
        </div>
  )

  if (embedded) {
    return wizard
  }

  return (
    <section className="flex flex-col rounded-2xl border border-nx-brand/25 bg-gradient-to-b from-white to-nx-brand/[0.04] shadow-sm">
      <button
        type="button"
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left sm:px-5"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <div>
          <p className="text-[10px] font-bold uppercase tracking-wide text-nx-brand">Empezar</p>
          <h2 className="text-base font-semibold text-nx-ink">Empezá a usar Nexus</h2>
          <p className="mt-0.5 text-xs text-nx-muted">
            {done}/{STEPS.length} pasos hechos · progreso en este navegador
          </p>
        </div>
        <span className="text-lg text-nx-muted" aria-hidden>
          {open ? '▾' : '▸'}
        </span>
      </button>
      {bodyOpen ? <div className="border-t border-nx-brand/15">{wizard}</div> : null}
    </section>
  )
}