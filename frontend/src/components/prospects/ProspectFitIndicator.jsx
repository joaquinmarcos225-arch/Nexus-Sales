/** Barra de score interno (heurística). No es un % medido de coincidencia real. */

function fitColorParts(value) {
  const v = Math.max(0, Math.min(100, Number(value) || 0))
  const hue = 48 + (v / 100) * 92
  const saturation = 28 + (v / 100) * 52
  const lightness = 58 - (v / 100) * 18
  return { v: Math.round(v), hue, saturation, lightness }
}

export function prospectFitPercent(prospect) {
  return fitColorParts(prospect?.compatibility_score).v
}

const SCORE_HINT =
  'Score interno (cargo, industria, país). No es un porcentaje medido de coincidencia real con el ICP.'

export function ProspectFitIndicator({ score, className = '' }) {
  const { v, hue, saturation, lightness } = fitColorParts(score)
  const fill = `hsl(${hue}, ${saturation}%, ${lightness}%)`
  const label = `hsl(${hue}, ${Math.min(85, saturation + 8)}%, ${Math.max(22, lightness - 22)}%)`

  return (
    <div className={['mt-1.5', className].filter(Boolean).join(' ')} title={SCORE_HINT}>
      <div className="mb-0.5 flex items-center justify-between gap-2">
        <span className="text-[10px] font-medium text-nx-ink/50">Score interno</span>
        <span className="text-[10px] font-semibold tabular-nums" style={{ color: label }}>
          {v}
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-nx-border/80">
        <div
          className="h-full rounded-full transition-[width] duration-300"
          style={{ width: `${v}%`, backgroundColor: fill }}
          role="progressbar"
          aria-valuenow={v}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label={`Score interno ${v} de 100`}
        />
      </div>
    </div>
  )
}
