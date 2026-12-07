import { useState } from 'react'
import { Link } from 'react-router-dom'

function paceLabel(minutes) {
  const m = Number(minutes) || 0
  if (m <= 0) return null
  if (m < 2) return 'cada 1 o 2 minutos'
  if (m < 60) return `cada ~${Math.round(m)} minutos`
  return `cada ~${Math.round(m / 60)} h`
}

/**
 * Cuidado de la casilla Gmail: cupo de hoy, por qué (arranque gradual / freno)
 * y avisos del dominio (SPF, DKIM, DMARC) con los pasos para arreglarlo.
 */
export function MailboxHealthCard({ mailbox }) {
  const [openFix, setOpenFix] = useState(false)
  if (!mailbox) return null

  const cap = Number(mailbox.cap_today) || 0
  const base = Number(mailbox.base_limit) || cap
  const sent = Number(mailbox.sent_24h) || 0
  const braked = Number(mailbox.brake_level) > 0
  const issues = mailbox.domain?.issues || []
  const pace = paceLabel(mailbox.gap_minutes)

  let tone = 'border-emerald-200 bg-emerald-50/50 text-emerald-950'
  let title = 'Casilla sana'
  let detail = `Hasta ${cap} mails por día${pace ? `, repartidos en el horario laboral (uno ${pace})` : ''}.`
  if (braked) {
    tone = 'border-amber-300 bg-amber-50 text-amber-950'
    title = 'Envío reducido para cuidar tu casilla'
    detail = `${mailbox.brake_reason ? `Motivo: ${mailbox.brake_reason}. ` : ''}Hoy salen hasta ${cap} mails (normal: ${base}). Se recupera solo si los próximos días vienen bien.`
  } else if (mailbox.ramping) {
    tone = 'border-sky-200 bg-sky-50/60 text-sky-950'
    title = `Casilla en arranque · día ${mailbox.ramp_day ?? 1}`
    detail = `Para que Gmail no la marque como spam, empezamos de a poco: hoy hasta ${cap} mails y sube 20 por día hasta ${base}.`
  }

  return (
    <div className="space-y-2">
      {mailbox.gmail_disconnected ? (
        <div className="rounded-xl border border-rose-300 bg-rose-50 px-3 py-2.5 text-rose-950">
          <p className="text-[12px] font-semibold">Tu Gmail se desconectó</p>
          <p className="mt-1 text-[11px] leading-snug opacity-90">
            Google cortó el acceso y los mails de la secuencia están frenados.{' '}
            <Link to="/integraciones" className="font-semibold underline underline-offset-2">
              Reconectá Google en Integraciones
            </Link>{' '}
            y siguen solos desde donde quedaron.
          </p>
        </div>
      ) : null}
      <div className={`rounded-xl border px-3 py-2.5 ${tone}`}>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="text-[12px] font-semibold">{title}</p>
          <p className="text-[11px] tabular-nums">
            Últimas 24 h: <span className="font-semibold">{sent}/{cap}</span>
            {Number(mailbox.bounces_24h) > 0 ? ` · ${mailbox.bounces_24h} rebotados` : ''}
          </p>
        </div>
        <p className="mt-1 text-[11px] leading-snug opacity-90">{detail}</p>
        {mailbox.ramping || braked ? (
          <details className="mt-2 text-[11px] leading-snug opacity-90">
            <summary className="cursor-pointer font-semibold underline-offset-2 hover:underline">
              Cómo cuidar el arranque de Gmail
            </summary>
            <ol className="mt-1.5 list-decimal space-y-1 pl-4">
              <li>Usá Google Workspace con dominio propio cuando puedas (mejor que @gmail.com personal).</li>
              <li>Dejá SPF, DKIM y DMARC en verde (abajo te avisamos si falta algo).</li>
              <li>Nexus ya sube de a ~20 mails por día hasta el tope; no fuerces ráfagas a mano el mismo día.</li>
              <li>Si hay rebotes, frenamos solos: revisá que el mail del prospecto exista antes de insistir.</li>
              <li>No mezcles otras tools de envío masivo sobre la misma casilla mientras corre la secuencia.</li>
            </ol>
          </details>
        ) : null}
      </div>

      {issues.length ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50/60 px-3 py-2.5 text-rose-950">
          <button
            type="button"
            className="flex w-full items-center justify-between gap-2 text-left"
            aria-expanded={openFix}
            onClick={() => setOpenFix((v) => !v)}
          >
            <span className="text-[12px] font-semibold">
              Tu dominio {mailbox.domain?.domain} necesita ajustes ({issues.map((i) => i.key.toUpperCase()).join(', ')})
            </span>
            <span className="text-[11px] font-semibold underline-offset-2 hover:underline">
              {openFix ? 'Ocultar' : 'Cómo arreglarlo'}
            </span>
          </button>
          <p className="mt-1 text-[11px] leading-snug opacity-90">
            Sin esto, Gmail y Outlook desconfían de tus mails y pueden mandarlos a spam.
          </p>
          {openFix ? (
            <ol className="mt-2 list-decimal space-y-1.5 pl-4 text-[11px] leading-snug">
              {issues.map((i) => (
                <li key={i.key}>
                  <span className="font-semibold">{i.title}.</span> {i.fix}
                </li>
              ))}
              <li>Lo hace quien administra el dominio (donde compraron el dominio o Google Workspace). Al día siguiente lo volvemos a revisar solo.</li>
            </ol>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
