import { useCallback, useEffect, useId, useLayoutEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { useLocation } from 'react-router-dom'
import { useTutorial } from '../../context/TutorialContext.jsx'

const PAD = 8

function isRectVisible(r) {
  return (
    r.width >= 8 &&
    r.height >= 8 &&
    r.bottom > 8 &&
    r.right > 8 &&
    r.left < window.innerWidth - 8 &&
    r.top < window.innerHeight - 8
  )
}

function resolveTourElement(selector) {
  const nodes = document.querySelectorAll(selector)
  if (nodes.length === 0) {
    return null
  }
  for (const el of nodes) {
    if (isRectVisible(el.getBoundingClientRect())) {
      return el
    }
  }
  return nodes[0]
}

function useViewportSize() {
  const [size, setSize] = useState(() => ({
    w: typeof window !== 'undefined' ? window.innerWidth : 0,
    h: typeof window !== 'undefined' ? window.innerHeight : 0,
  }))

  useEffect(() => {
    function onResize() {
      setSize({ w: window.innerWidth, h: window.innerHeight })
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  return size
}

/**
 * @param {{ rect: { top: number, left: number, width: number, height: number } | null, maskId: string, w: number, h: number, onDismiss: () => void }} props
 */
function TutorialDimBackdrop({ rect, maskId, w, h, onDismiss }) {
  return (
    <svg
      className="pointer-events-auto absolute inset-0 z-0 h-full w-full"
      viewBox={`0 0 ${w} ${h}`}
      preserveAspectRatio="none"
      onClick={onDismiss}
      aria-hidden
    >
      <defs>
        <mask id={maskId} maskUnits="userSpaceOnUse" x="0" y="0" width={w} height={h}>
          <rect x="0" y="0" width={w} height={h} fill="white" />
          {rect ? (
            <rect
              x={rect.left}
              y={rect.top}
              width={rect.width}
              height={rect.height}
              rx="12"
              ry="12"
              fill="black"
            />
          ) : null}
        </mask>
      </defs>
      <rect x="0" y="0" width={w} height={h} fill="rgba(15, 23, 42, 0.48)" mask={`url(#${maskId})`} />
    </svg>
  )
}

/**
 * @param {{ rect: { top: number, left: number, width: number, height: number } }} props
 */
function TutorialHighlightRing({ rect }) {
  return (
    <div
      className="pointer-events-none absolute z-[1] rounded-xl border-[3px] border-red-600 bg-transparent shadow-[0_0_0_1px_rgb(220_38_38_/_0.5),0_0_18px_rgb(220_38_38_/_0.4)]"
      style={{
        top: rect.top,
        left: rect.left,
        width: rect.width,
        height: rect.height,
      }}
      aria-hidden
    />
  )
}

function useTargetRect(selector, stepIndex, pathname) {
  const [rect, setRect] = useState(null)

  useEffect(() => {
    if (!selector?.includes('nav-')) {
      return undefined
    }
    window.dispatchEvent(new CustomEvent('nx:tutorial-need-nav'))
    return undefined
  }, [selector, stepIndex])

  const measure = useCallback(() => {
    if (!selector) {
      setRect(null)
      return
    }
    const el = resolveTourElement(selector)
    if (!el) {
      setRect(null)
      return
    }
    const r = el.getBoundingClientRect()
    if (selector.includes('nav-') && !isRectVisible(r)) {
      window.dispatchEvent(new CustomEvent('nx:tutorial-need-nav'))
    }
    setRect({
      top: r.top - PAD,
      left: r.left - PAD,
      width: r.width + PAD * 2,
      height: r.height + PAD * 2,
    })
    el.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selector])

  useLayoutEffect(() => {
    measure()
    const timers = [80, 200, 450, 900].map((ms) => window.setTimeout(measure, ms))
    const poll = window.setInterval(measure, 150)
    const stopPoll = window.setTimeout(() => window.clearInterval(poll), 2000)
    return () => {
      timers.forEach((id) => window.clearTimeout(id))
      window.clearInterval(poll)
      window.clearTimeout(stopPoll)
    }
  }, [measure, stepIndex, pathname])

  useEffect(() => {
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, true)
    return () => {
      window.removeEventListener('resize', measure)
      window.removeEventListener('scroll', measure, true)
    }
  }, [measure])

  return rect
}

function cardPosition(rect) {
  if (!rect) {
    return { top: '50%', left: '50%', transform: 'translate(-50%, -50%)', maxWidth: '22rem' }
  }
  const below = rect.top + rect.height + 16
  const fitsBelow = below + 200 < window.innerHeight
  if (fitsBelow) {
    return {
      top: below,
      left: Math.max(16, Math.min(rect.left, window.innerWidth - 360)),
      maxWidth: '22rem',
    }
  }
  return {
    top: Math.max(16, rect.top - 200),
    left: Math.max(16, Math.min(rect.left, window.innerWidth - 360)),
    maxWidth: '22rem',
  }
}

export function TutorialOverlay() {
  const { active, currentStep, stepIndex, steps, goNext, goPrev, dismissTutorial, markCompleted } =
    useTutorial()
  const { pathname } = useLocation()
  const rect = useTargetRect(active ? currentStep?.target : null, stepIndex, pathname)
  const { w, h } = useViewportSize()
  const maskId = useId().replace(/:/g, '')

  if (!active || !currentStep) {
    return null
  }

  const pos = cardPosition(rect)
  const isLast = stepIndex >= steps.length - 1

  return createPortal(
    <div
      className="pointer-events-none fixed inset-0 z-[200]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="nexus-tutorial-title"
    >
      <TutorialDimBackdrop rect={rect} maskId={maskId} w={w} h={h} onDismiss={dismissTutorial} />
      {rect ? <TutorialHighlightRing rect={rect} /> : null}
      <div
        className="pointer-events-auto absolute z-10 rounded-xl border border-nx-border bg-nx-card p-4 shadow-xl"
        style={pos}
        onClick={(event) => event.stopPropagation()}
      >
        <p className="text-[10px] font-semibold uppercase tracking-wider text-nx-brand">
          Tutorial · {stepIndex + 1} / {steps.length}
        </p>
        <h2 id="nexus-tutorial-title" className="mt-1 text-base font-semibold text-nx-ink">
          {currentStep.title}
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-nx-muted">{currentStep.body}</p>
        {!rect ? (
          <p className="mt-2 text-xs text-zinc-700">
            Abrí el menú lateral si no ves el elemento resaltado.
          </p>
        ) : null}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button type="button" className="nx-btn nx-btn-ghost text-xs" onClick={dismissTutorial}>
            Salir
          </button>
          <button
            type="button"
            className="nx-btn nx-btn-ghost text-xs"
            onClick={goPrev}
            disabled={stepIndex === 0}
          >
            Anterior
          </button>
          <button type="button" className="nx-btn nx-btn-primary text-xs" onClick={isLast ? markCompleted : goNext}>
            {isLast ? 'Finalizar' : 'Siguiente'}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  )
}