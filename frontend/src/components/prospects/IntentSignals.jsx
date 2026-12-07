const LEVEL_STYLE = {
  alta: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  media: 'border-amber-200 bg-amber-50 text-amber-800',
}

const LEVEL_LABEL = { alta: 'Alta', media: 'Media' }

function mentionText(mention) {
  if (!mention) return null
  if (mention.status === 'verified' && mention.used) return 'Mencionado en el 1er mensaje (verificado en la web)'
  if (mention.status === 'verified') return 'Búsqueda verificada en la web'
  if (mention.status === 'unverified') return 'No se pudo verificar en la web: no se menciona'
  return null
}

export function IntentSignals({ signals }) {
  const level = signals?.level
  if (!signals || !LEVEL_LABEL[level]) {
    return <span className="text-[11px] text-nx-muted">Sin señales</span>
  }
  const mention = mentionText(signals.mention)
  return (
    <div className="max-w-[16rem] space-y-1">
      <span
        className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${LEVEL_STYLE[level]}`}
      >
        {LEVEL_LABEL[level]}
      </span>
      {(signals.items || []).map((item) => (
        <p key={item} className="text-[11px] leading-snug text-nx-ink">
          {item}
        </p>
      ))}
      {mention ? (
        <p className="text-[10px] leading-snug text-nx-muted">
          {mention}
          {signals.mention?.evidence_url ? (
            <>
              {' · '}
              <a
                href={signals.mention.evidence_url}
                target="_blank"
                rel="noreferrer"
                className="underline hover:text-nx-ink"
              >
                fuente
              </a>
            </>
          ) : null}
        </p>
      ) : null}
    </div>
  )
}
