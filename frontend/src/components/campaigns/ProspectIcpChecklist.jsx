function criterionText(item) {
  if (item.state === 'mismatch') return `${item.label}: no cumple`
  if (item.state === 'unknown') return `${item.label}: sin dato suficiente`
  return `${item.label}: cumple`
}

function stateClasses(state) {
  if (state === 'mismatch') {
    return 'border-red-300 bg-red-50 text-red-800'
  }
  if (state === 'unknown') {
    return 'border-amber-300 bg-amber-50 text-amber-950'
  }
  return 'border-emerald-300 bg-emerald-50 text-emerald-800'
}

function stateIcon(state) {
  if (state === 'mismatch') return '✕'
  if (state === 'unknown') return '?'
  return '✓'
}

export function ProspectIcpChecklist({ prospect, className = '' }) {
  const items = Array.isArray(prospect?.icp_checklist) ? prospect.icp_checklist : []
  if (items.length === 0) return null

  const showScore =
    prospect?.icp_fit_score_displayable &&
    typeof prospect?.icp_fit_score === 'number'

  return (
    <div className={`mt-2 space-y-2 ${className}`.trim()} aria-label="Coincidencia con el ICP">
      {showScore ? (
        <p className="text-xs text-nx-muted">
          Match:{' '}
          <span className="font-semibold text-nx-ink">{prospect.icp_fit_score}%</span>
        </p>
      ) : null}
      <div className="flex max-w-3xl flex-wrap gap-1.5">
        {items.map((item) => {
          const title = [
            `Buscado: ${item.target || '—'}`,
            `Encontrado: ${item.actual || '—'}`,
            item.reason || '',
            item.provenance ? `Procedencia: ${item.provenance}` : '',
          ]
            .filter(Boolean)
            .join(' · ')

          return (
            <span
              key={item.key}
              title={title}
              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${stateClasses(item.state)}`}
            >
              <span aria-hidden="true">{stateIcon(item.state)}</span>
              <span>{criterionText(item)}</span>
            </span>
          )
        })}
      </div>
    </div>
  )
}
